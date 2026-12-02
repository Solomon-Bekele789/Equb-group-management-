import 'package:equb_app/core/api/api_client.dart';
import 'package:equb_app/core/auth/auth_service.dart';
import 'package:equb_app/core/cache/app_database.dart';
import 'package:equb_app/core/sync/sync_service.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class AuthState {
  const AuthState({
    this.isAuthenticated = false,
    this.userId,
    this.displayName,
    this.email,
    this.language = 'en',
    this.calendar = 'gregorian',
  });

  final bool isAuthenticated;
  final String? userId;
  final String? displayName;
  final String? email;
  final String language;
  final String calendar;

  AuthState copyWith({
    bool? isAuthenticated,
    String? userId,
    String? displayName,
    String? email,
    String? language,
    String? calendar,
  }) =>
      AuthState(
        isAuthenticated: isAuthenticated ?? this.isAuthenticated,
        userId: userId ?? this.userId,
        displayName: displayName ?? this.displayName,
        email: email ?? this.email,
        language: language ?? this.language,
        calendar: calendar ?? this.calendar,
      );
}

class GroupSelection {
  const GroupSelection({
    required this.groupId,
    required this.groupName,
    required this.role,
    this.currency = 'ETB',
  });

  final String groupId;
  final String groupName;
  final String role;
  final String currency;
}

class SyncStatusState {
  const SyncStatusState({
    this.queuedCount = 0,
    this.rejectedCount = 0,
    this.syncInProgress = false,
    this.lastSyncedAt,
  });

  final int queuedCount;
  final int rejectedCount;
  final bool syncInProgress;
  final DateTime? lastSyncedAt;
}

final appDatabaseProvider = Provider<AppDatabase>((_) => AppDatabase());

final authServiceProvider = Provider<AuthService>(
  (ref) => AuthService(database: ref.watch(appDatabaseProvider)),
);

final connectivityProvider = StateProvider<bool>((_) => true);
final themeProvider = StateProvider<ThemeMode>((_) => ThemeMode.system);
final localeProvider = StateProvider<Locale>((_) => const Locale('en'));
final calendarProvider = StateProvider<String>((_) => 'gregorian');
final currentGroupProvider = StateProvider<GroupSelection?>((_) => null);
final unreadNotificationsProvider = StateProvider<int>((_) => 0);
final pendingApprovalsProvider = StateProvider<int>((_) => 0);

final authProvider = StateProvider<AuthState>((_) => const AuthState());

final apiClientProvider = Provider<ApiClient>((ref) {
  final authSvc = ref.watch(authServiceProvider);
  const baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );
  return ApiClient(
    baseUrl: baseUrl,
    getAccessToken: () => authSvc.currentAccessToken,
    refreshAccessToken: authSvc.refreshSession,
    onAuthFailure: () async {
      await authSvc.signOut();
      ref.read(authProvider.notifier).state = const AuthState();
    },
    getLanguage: () => ref.read(localeProvider).languageCode,
    isOnline: () => ref.read(connectivityProvider),
  );
});

final syncServiceProvider = Provider<SyncService>(
  (ref) => SyncService(
    apiClient: ref.watch(apiClientProvider),
    database: ref.watch(appDatabaseProvider),
  ),
);

final syncStatusProvider = StateProvider<SyncStatusState>((ref) {
  final db = ref.watch(appDatabaseProvider);
  return SyncStatusState(
    queuedCount: db.pendingQueueItems().length,
    rejectedCount: db.rejectedQueueItems().length,
  );
});
