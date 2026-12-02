import 'package:equb_app/core/notifications/push_service.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('MoneyText, OfflineBanner, and RoleGuard render expected states', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Column(
            children: [
              OfflineBanner(isOffline: true, pendingCount: 2),
              MoneyText('1250.50', currency: 'ETB', locale: 'en'),
              RoleGuard(
                allowedRoles: {'owner'},
                currentRole: 'member',
                child: Text('Hidden Owner Action'),
              ),
              RoleGuard(
                allowedRoles: {'owner', 'treasurer'},
                currentRole: 'treasurer',
                child: Text('Visible Treasurer Action'),
              ),
            ],
          ),
        ),
      ),
    );

    expect(find.text('ETB 1,250.50'), findsOneWidget);
    expect(find.textContaining('2 queued'), findsOneWidget);
    expect(find.text('Hidden Owner Action'), findsNothing);
    expect(find.text('Visible Treasurer Action'), findsOneWidget);
  });

  test('PushService resolves notification deep links per D05 §8.3', () {
    expect(
      PushService.resolveDeepLink({
        'type': 'payment.verified',
        'group_id': 'g1',
        'entity_id': 'p1',
      }),
      '/groups/g1/payments/p1',
    );
    expect(
      PushService.resolveDeepLink({
        'type': 'approval.requested',
        'entity_id': 'a1',
      }),
      '/approvals/a1',
    );
  });
}
