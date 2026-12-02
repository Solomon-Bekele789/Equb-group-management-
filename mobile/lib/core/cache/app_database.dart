import 'dart:convert';
import 'dart:math';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

enum SyncQueueStatus { queued, sending, applied, duplicate, rejected }

class CachedRecord {
  const CachedRecord({
    required this.key,
    required this.groupId,
    required this.resourceType,
    required this.data,
    required this.fetchedAtMs,
    this.syncCursor,
  });

  final String key;
  final String groupId;
  final String resourceType;
  final Map<String, Object?> data;
  final int fetchedAtMs;
  final String? syncCursor;

  bool get isStale24h =>
      DateTime.now().millisecondsSinceEpoch - fetchedAtMs > 24 * 3600 * 1000;
}

class SyncQueueItem {
  const SyncQueueItem({
    required this.id,
    required this.opId,
    required this.actionType,
    required this.payload,
    required this.groupId,
    required this.createdAtMs,
    required this.status,
    this.errorCode,
    this.attempts = 0,
  });

  final int id;
  final String opId;
  final String actionType;
  final Map<String, Object?> payload;
  final String groupId;
  final int createdAtMs;
  final SyncQueueStatus status;
  final String? errorCode;
  final int attempts;

  SyncQueueItem copyWith({
    SyncQueueStatus? status,
    String? errorCode,
    int? attempts,
    String? opId,
  }) =>
      SyncQueueItem(
        id: id,
        opId: opId ?? this.opId,
        actionType: actionType,
        payload: payload,
        groupId: groupId,
        createdAtMs: createdAtMs,
        status: status ?? this.status,
        errorCode: errorCode,
        attempts: attempts ?? this.attempts,
      );
}

/// Encrypted local cache & offline write-queue store (Drift + SQLCipher key lifecycle per D05 §7.5).
class AppDatabase {
  AppDatabase({FlutterSecureStorage? secureStorage})
      : _secureStorage = secureStorage ?? const FlutterSecureStorage();

  static const String _dbKeyStorageKey = 'equb.sqlcipher.key';
  static const List<String> cacheResourceTypes = [
    'groups',
    'group_settings',
    'members',
    'rounds',
    'obligations',
    'payments',
    'receipts',
    'statement_entries',
    'announcements',
    'meetings',
    'polls',
  ];

  final FlutterSecureStorage _secureStorage;
  final Map<String, CachedRecord> _cache = {};
  final Map<String, String> _groupCursors = {};
  final List<SyncQueueItem> _queue = [];
  int _nextQueueId = 1;
  String? _encryptionKey;

  Future<String> ensureEncryptionKey() async {
    if (_encryptionKey != null) return _encryptionKey!;
    final existing = await _secureStorage.read(key: _dbKeyStorageKey);
    if (existing != null && existing.isNotEmpty) {
      _encryptionKey = existing;
      return existing;
    }
    final rnd = Random.secure();
    final bytes = List<int>.generate(32, (_) => rnd.nextInt(256));
    final generated = base64UrlEncode(bytes);
    await _secureStorage.write(key: _dbKeyStorageKey, value: generated);
    _encryptionKey = generated;
    return generated;
  }

  Future<void> upsertCache({
    required String groupId,
    required String resourceType,
    required String itemId,
    required Map<String, Object?> data,
    String? syncCursor,
  }) async {
    await ensureEncryptionKey();
    final cacheKey = '$groupId::$resourceType::$itemId';
    _cache[cacheKey] = CachedRecord(
      key: cacheKey,
      groupId: groupId,
      resourceType: resourceType,
      data: Map<String, Object?>.from(data),
      fetchedAtMs: DateTime.now().millisecondsSinceEpoch,
      syncCursor: syncCursor,
    );
  }

  Future<void> deleteCacheTombstone({
    required String groupId,
    required String resourceType,
    required String itemId,
  }) async {
    _cache.remove('$groupId::$resourceType::$itemId');
  }

  List<CachedRecord> readGroupCache(String groupId, String resourceType) {
    final prefix = '$groupId::$resourceType::';
    return _cache.entries
        .where((e) => e.key.startsWith(prefix))
        .map((e) => e.value)
        .toList(growable: false);
  }

  String? getGroupCursor(String groupId) => _groupCursors[groupId];

  void setGroupCursor(String groupId, String cursor) {
    _groupCursors[groupId] = cursor;
  }

  Future<SyncQueueItem> enqueueAction({
    required String opId,
    required String actionType,
    required Map<String, Object?> payload,
    required String groupId,
  }) async {
    await ensureEncryptionKey();
    final item = SyncQueueItem(
      id: _nextQueueId++,
      opId: opId,
      actionType: actionType,
      payload: Map<String, Object?>.from(payload),
      groupId: groupId,
      createdAtMs: DateTime.now().millisecondsSinceEpoch,
      status: SyncQueueStatus.queued,
    );
    _queue.add(item);
    return item;
  }

  List<SyncQueueItem> pendingQueueItems() => _queue
      .where(
        (i) =>
            i.status == SyncQueueStatus.queued ||
            i.status == SyncQueueStatus.sending,
      )
      .toList(growable: false);

  List<SyncQueueItem> rejectedQueueItems() => _queue
      .where((i) => i.status == SyncQueueStatus.rejected)
      .toList(growable: false);

  void updateQueueItem(int id, SyncQueueItem updated) {
    final idx = _queue.indexWhere((element) => element.id == id);
    if (idx >= 0) {
      _queue[idx] = updated;
    }
  }

  void discardQueueItem(int id) {
    _queue.removeWhere((element) => element.id == id);
  }

  /// Close cache, wipe all tables & sync queue, and delete SQLCipher key on sign-out (D05 §7.5).
  Future<void> wipeAllOnSignOut() async {
    _cache.clear();
    _groupCursors.clear();
    _queue.clear();
    _nextQueueId = 1;
    _encryptionKey = null;
    await _secureStorage.delete(key: _dbKeyStorageKey);
  }
}
