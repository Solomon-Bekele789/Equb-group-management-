import 'package:equb_app/core/api/api_client.dart';
import 'package:equb_app/core/cache/app_database.dart';
import 'package:uuid/uuid.dart';

class SyncSummary {
  const SyncSummary({
    required this.applied,
    required this.duplicates,
    required this.rejected,
    required this.syncedAt,
  });

  final int applied;
  final int duplicates;
  final int rejected;
  final DateTime syncedAt;
}

/// Manages incremental pulls (`GET /sync/since`) and offline write-queue replay (`POST /sync/changes`).
class SyncService {
  SyncService({
    required ApiClient apiClient,
    required AppDatabase database,
    Uuid? uuid,
  })  : _apiClient = apiClient,
        _database = database,
        _uuid = uuid ?? const Uuid();

  static const Set<String> whitelistedOfflineActions = {
    'payment_submit',
    'vote_cast',
    'meeting_rsvp',
    'notifications_read',
  };

  final ApiClient _apiClient;
  final AppDatabase _database;
  final Uuid _uuid;

  Future<SyncQueueItem> queueOfflineAction({
    required String actionType,
    required Map<String, Object?> payload,
    required String groupId,
  }) async {
    if (!whitelistedOfflineActions.contains(actionType)) {
      throw const OfflineActionNotAllowedException();
    }
    return _database.enqueueAction(
      opId: _uuid.v4(),
      actionType: actionType,
      payload: payload,
      groupId: groupId,
    );
  }

  Future<SyncSummary> replayQueuedWrites() async {
    final pending = _database.pendingQueueItems();
    var applied = 0;
    var duplicates = 0;
    var rejected = 0;

    if (pending.isEmpty) {
      return SyncSummary(
        applied: 0,
        duplicates: 0,
        rejected: 0,
        syncedAt: DateTime.now().toUtc(),
      );
    }

    // Batch in slices of 20 matching D03 B20 limit.
    for (var offset = 0; offset < pending.length; offset += 20) {
      final slice = pending.sublist(
        offset,
        offset + 20 > pending.length ? pending.length : offset + 20,
      );
      final body = {
        'items': slice
            .map(
              (item) => {
                'op_id': item.opId,
                'type': item.actionType,
                'client_timestamp': DateTime.fromMillisecondsSinceEpoch(
                  item.createdAtMs,
                  isUtc: true,
                ).toIso8601String(),
                'payload': item.payload,
              },
            )
            .toList(growable: false),
      };
      final resp = await _apiClient.post<Map<String, Object?>>(
        '/api/v1/sync/changes',
        data: body,
        idempotencyKey: _uuid.v4(),
      );
      final rawResults = (resp['results'] as List<Object?>?) ?? const [];
      for (final raw in rawResults) {
        if (raw is! Map<String, Object?>) continue;
        final opId = raw['op_id']?.toString();
        final statusStr = raw['status']?.toString();
        final errorCode = raw['error_code']?.toString();
        final matched = slice.where((s) => s.opId == opId).firstOrNull;
        if (matched == null) continue;

        if (statusStr == 'applied') {
          applied++;
          _database.updateQueueItem(
            matched.id,
            matched.copyWith(
              status: SyncQueueStatus.applied,
              attempts: matched.attempts + 1,
            ),
          );
        } else if (statusStr == 'duplicate') {
          duplicates++;
          _database.updateQueueItem(
            matched.id,
            matched.copyWith(
              status: SyncQueueStatus.duplicate,
              attempts: matched.attempts + 1,
            ),
          );
        } else {
          rejected++;
          _database.updateQueueItem(
            matched.id,
            matched.copyWith(
              status: SyncQueueStatus.rejected,
              errorCode: errorCode,
              attempts: matched.attempts + 1,
            ),
          );
        }
      }
    }

    return SyncSummary(
      applied: applied,
      duplicates: duplicates,
      rejected: rejected,
      syncedAt: DateTime.now().toUtc(),
    );
  }

  Future<void> pullGroupUpdates(String groupId) async {
    final cursor = _database.getGroupCursor(groupId);
    final resp = await _apiClient.get<Map<String, Object?>>(
      '/api/v1/sync/since',
      queryParameters: {
        'group_id': groupId,
        if (cursor != null) 'cursor': cursor,
      },
    );
    final nextCursor = resp['cursor']?.toString();
    final upserts = resp['upserts'] as Map<String, Object?>? ?? const {};
    for (final entry in upserts.entries) {
      final resourceType = entry.key;
      final rows = entry.value as List<Object?>? ?? const [];
      for (final row in rows) {
        if (row is Map<String, Object?>) {
          final id = row['id']?.toString();
          if (id != null) {
            await _database.upsertCache(
              groupId: groupId,
              resourceType: resourceType,
              itemId: id,
              data: row,
              syncCursor: nextCursor,
            );
          }
        }
      }
    }
    final tombstones = resp['tombstones'] as List<Object?>? ?? const [];
    for (final raw in tombstones) {
      if (raw is Map<String, Object?>) {
        final type = raw['resource_type']?.toString();
        final id = raw['id']?.toString();
        if (type != null && id != null) {
          final mapped = type == 'membership'
              ? 'memberships'
              : type == 'announcement'
                  ? 'announcements'
                  : type;
          await _database.deleteCacheTombstone(
            groupId: groupId,
            resourceType: mapped,
            itemId: id,
          );
        }
      }
    }
    if (nextCursor != null) {
      _database.setGroupCursor(groupId, nextCursor);
    }
  }

  Future<SyncSummary> syncGroup(String groupId) async {
    final summary = await replayQueuedWrites();
    await pullGroupUpdates(groupId);
    return summary;
  }

  Future<void> retryRejectedItem(int queueId) async {
    final items = _database.rejectedQueueItems().where((e) => e.id == queueId);
    for (final item in items) {
      _database.updateQueueItem(
        item.id,
        item.copyWith(
          status: SyncQueueStatus.queued,
          opId: _uuid.v4(),
        ),
      );
    }
  }
}

class OfflineActionNotAllowedException implements Exception {
  const OfflineActionNotAllowedException();
}
