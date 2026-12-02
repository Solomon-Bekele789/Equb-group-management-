import 'dart:async';

import 'package:dio/dio.dart';
import 'package:uuid/uuid.dart';

class ApiFieldDetail {
  const ApiFieldDetail({required this.field, required this.issueKey});
  final String field;
  final String issueKey;
}

class ApiException implements Exception {
  const ApiException({
    required this.statusCode,
    required this.code,
    required this.messageKey,
    required this.message,
    this.details = const [],
  });

  final int statusCode;
  final String code;
  final String messageKey;
  final String message;
  final List<ApiFieldDetail> details;

  @override
  String toString() => 'ApiException($statusCode, $code): $message';
}

class OfflineReadException implements Exception {
  const OfflineReadException();
}

/// Singleton Dio API client enforcing the exact 7-interceptor order from D05 §5.2.
class ApiClient {
  ApiClient({
    required String baseUrl,
    required String? Function() getAccessToken,
    required Future<String?> Function() refreshAccessToken,
    required Future<void> Function() onAuthFailure,
    required String Function() getLanguage,
    required bool Function() isOnline,
    Dio? dio,
  }) : _dio = dio ??
            Dio(
              BaseOptions(
                baseUrl: baseUrl,
                connectTimeout: const Duration(seconds: 15),
                receiveTimeout: const Duration(seconds: 30),
              ),
            ) {
    const uuid = Uuid();
    _dio.interceptors.addAll([
      // 1. AuthInterceptor
      InterceptorsWrapper(
        onRequest: (options, handler) {
          final isPublic = options.extra['public'] == true;
          final token = getAccessToken();
          if (!isPublic && token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
        onError: (err, handler) async {
          if (err.response?.statusCode == 401 &&
              err.requestOptions.extra['authRetried'] != true) {
            final newToken = await refreshAccessToken();
            if (newToken != null && newToken.isNotEmpty) {
              err.requestOptions.extra['authRetried'] = true;
              err.requestOptions.headers['Authorization'] = 'Bearer $newToken';
              final clone = await _dio.fetch<Object?>(err.requestOptions);
              handler.resolve(clone);
              return;
            }
            await onAuthFailure();
          }
          handler.next(err);
        },
      ),
      // 2. RequestIdInterceptor
      InterceptorsWrapper(
        onRequest: (options, handler) {
          options.headers.putIfAbsent('X-Request-ID', uuid.v4);
          handler.next(options);
        },
      ),
      // 3. IdempotencyInterceptor
      InterceptorsWrapper(
        onRequest: (options, handler) {
          final m = options.method.toUpperCase();
          if (m == 'POST' || m == 'PUT' || m == 'PATCH' || m == 'DELETE') {
            options.headers.putIfAbsent('Idempotency-Key', uuid.v4);
          }
          handler.next(options);
        },
      ),
      // 4. LanguageInterceptor
      InterceptorsWrapper(
        onRequest: (options, handler) {
          options.headers['Accept-Language'] =
              getLanguage() == 'am' ? 'am' : 'en';
          handler.next(options);
        },
      ),
      // 5. ConnectivityInterceptor
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (!isOnline()) {
            if (options.method.toUpperCase() == 'GET') {
              handler.reject(
                DioException(
                  requestOptions: options,
                  error: const OfflineReadException(),
                  type: DioExceptionType.connectionError,
                ),
              );
              return;
            }
            handler.reject(
              DioException(
                requestOptions: options,
                error: const ApiException(
                  statusCode: 0,
                  code: 'OFFLINE',
                  messageKey: 'common.actionRequiresOnline',
                  message: 'This action requires an internet connection.',
                ),
                type: DioExceptionType.connectionError,
              ),
            );
            return;
          }
          handler.next(options);
        },
      ),
      // 6. ErrorInterceptor
      InterceptorsWrapper(
        onError: (err, handler) {
          if (err.error is OfflineReadException || err.error is ApiException) {
            handler.next(err);
            return;
          }
          final status = err.response?.statusCode ?? 0;
          final data = err.response?.data;
          if (data is Map<String, Object?>) {
            final rawDetails = data['details'] as List<Object?>? ?? const [];
            final details = rawDetails
                .whereType<Map<String, Object?>>()
                .map(
                  (d) => ApiFieldDetail(
                    field: d['field']?.toString() ?? '',
                    issueKey: d['issue_key']?.toString() ?? '',
                  ),
                )
                .toList(growable: false);
            handler.next(
              DioException(
                requestOptions: err.requestOptions,
                response: err.response,
                error: ApiException(
                  statusCode: status,
                  code: data['code']?.toString() ?? 'INTERNAL_ERROR',
                  messageKey: data['message_key']?.toString() ??
                      'errors.common.unexpected',
                  message: data['message']?.toString() ?? 'Request failed',
                  details: details,
                ),
              ),
            );
            return;
          }
          handler.next(
            DioException(
              requestOptions: err.requestOptions,
              error: const ApiException(
                statusCode: 0,
                code: 'NETWORK_ERROR',
                messageKey: 'common.actionRequiresOnline',
                message: 'Network error. Please try again.',
              ),
            ),
          );
        },
      ),
      // 7. RetryInterceptor (network & 429 backoff: 1s, 2s, 4s)
      InterceptorsWrapper(
        onError: (err, handler) async {
          final status = err.response?.statusCode ?? 0;
          final retries =
              (err.requestOptions.extra['retryCount'] as int?) ?? 0;
          final isRetryable = status == 429 ||
              err.type == DioExceptionType.connectionTimeout ||
              err.type == DioExceptionType.receiveTimeout;
          if (isRetryable &&
              retries < 3 &&
              err.error is! OfflineReadException) {
            final waitSec = 1 << retries;
            await Future<void>.delayed(Duration(seconds: waitSec));
            err.requestOptions.extra['retryCount'] = retries + 1;
            final res = await _dio.fetch<Object?>(err.requestOptions);
            handler.resolve(res);
            return;
          }
          handler.next(err);
        },
      ),
    ]);
  }

  final Dio _dio;

  Future<T> get<T>(
    String path, {
    Map<String, Object?>? queryParameters,
    bool isPublic = false,
  }) async {
    final resp = await _dio.get<T>(
      path,
      queryParameters: queryParameters,
      options: Options(extra: {'public': isPublic}),
    );
    return resp.data as T;
  }

  Future<T> post<T>(
    String path, {
    Object? data,
    String? idempotencyKey,
  }) async {
    final resp = await _dio.post<T>(
      path,
      data: data,
      options: Options(
        headers: {
          if (idempotencyKey != null) 'Idempotency-Key': idempotencyKey,
        },
      ),
    );
    return resp.data as T;
  }

  Future<T> patch<T>(
    String path, {
    Object? data,
    String? idempotencyKey,
  }) async {
    final resp = await _dio.patch<T>(
      path,
      data: data,
      options: Options(
        headers: {
          if (idempotencyKey != null) 'Idempotency-Key': idempotencyKey,
        },
      ),
    );
    return resp.data as T;
  }

  Future<T> put<T>(
    String path, {
    Object? data,
    String? idempotencyKey,
  }) async {
    final resp = await _dio.put<T>(
      path,
      data: data,
      options: Options(
        headers: {
          if (idempotencyKey != null) 'Idempotency-Key': idempotencyKey,
        },
      ),
    );
    return resp.data as T;
  }

  Future<void> delete(String path, {String? idempotencyKey}) async {
    await _dio.delete<void>(
      path,
      options: Options(
        headers: {
          if (idempotencyKey != null) 'Idempotency-Key': idempotencyKey,
        },
      ),
    );
  }

  Future<T> upload<T>(
    String path, {
    required FormData formData,
    void Function(int sent, int total)? onSendProgress,
  }) async {
    final resp = await _dio.post<T>(
      path,
      data: formData,
      onSendProgress: onSendProgress,
    );
    return resp.data as T;
  }
}
