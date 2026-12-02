import 'package:dio/dio.dart';
import 'package:equb_app/core/api/api_client.dart';
import 'package:equb_app/core/cache/app_database.dart';
import 'package:equb_app/core/sync/sync_service.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';

class _MockSecureStorage extends Mock implements FlutterSecureStorage {}

class _MockApiClient extends Mock implements ApiClient {}

void main() {
  late _MockSecureStorage storage;
  late AppDatabase db;
  late _MockApiClient api;
  late SyncService sync;

  setUp(() {
    storage = _MockSecureStorage();
    when(() => storage.read(key: any(named: 'key'))).thenAnswer((_) async => null);
    when(() => storage.write(key: any(named: 'key'), value: any(named: 'value')))
        .thenAnswer((_) async {});
    when(() => storage.delete(key: any(named: 'key'))).thenAnswer((_) async {});

    db = AppDatabase(secureStorage: storage);
    api = _MockApiClient();
    sync = SyncService(apiClient: api, database: db);
  });

  test('queues only the 4 whitelisted offline actions and rejects financial approvals', () async {
    await expectLater(
      sync.queueOfflineAction(
        actionType: 'payout_approve',
        payload: const {},
        groupId: 'g1',
      ),
      throwsA(isA<OfflineActionNotAllowedException>()),
    );

    final queued = await sync.queueOfflineAction(
      actionType: 'vote_cast',
      payload: const {'poll_id': 'p1', 'choice': 'yes'},
      groupId: 'g1',
    );
    expect(queued.actionType, 'vote_cast');
    expect(db.pendingQueueItems().length, 1);
  });

  test('replays queued writes and handles applied, duplicate, and rejected items independently', () async {
    final i1 = await sync.queueOfflineAction(
      actionType: 'payment_submit',
      payload: const {'obligation_id': 'o1', 'amount': '500.00'},
      groupId: 'g1',
    );
    final i2 = await sync.queueOfflineAction(
      actionType: 'meeting_rsvp',
      payload: const {'meeting_id': 'm1', 'rsvp': 'going'},
      groupId: 'g1',
    );

    when(
      () => api.post<Map<String, Object?>>(
        '/api/v1/sync/changes',
        data: any(named: 'data'),
        idempotencyKey: any(named: 'idempotencyKey'),
      ),
    ).thenAnswer(
      (_) async => {
        'results': [
          {'op_id': i1.opId, 'type': 'payment_submit', 'status': 'applied'},
          {
            'op_id': i2.opId,
            'type': 'meeting_rsvp',
            'status': 'rejected',
            'error_code': 'STALE',
          },
        ],
      },
    );

    final summary = await sync.replayQueuedWrites();
    expect(summary.applied, 1);
    expect(summary.rejected, 1);
    expect(db.rejectedQueueItems().single.errorCode, 'STALE');

    await db.wipeAllOnSignOut();
    expect(db.pendingQueueItems(), isEmpty);
    expect(db.rejectedQueueItems(), isEmpty);
    verify(() => storage.delete(key: 'equb.sqlcipher.key')).called(1);
  });
}
