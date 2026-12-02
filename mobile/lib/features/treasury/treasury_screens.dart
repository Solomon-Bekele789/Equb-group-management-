import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/security/screenshot_guard.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class PenaltyListScreen extends StatelessWidget {
  const PenaltyListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Penalties')),
        body: const EmptyState(title: 'Applied penalties'),
      );
}

class PayoutListScreen extends StatelessWidget {
  const PayoutListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Payouts')),
        body: const EmptyState(title: 'Group payouts'),
      );
}

class PayoutDetailScreen extends StatelessWidget {
  const PayoutDetailScreen({required this.groupId, required this.payoutId, super.key});
  final String groupId;
  final String payoutId;

  @override
  Widget build(BuildContext context) => ScreenshotGuard(
        child: Scaffold(
          appBar: AppBar(title: Text('Payout $payoutId')),
          body: const EmptyState(title: 'Payout details & disbursement evidence'),
        ),
      );
}

class CashbookScreen extends StatelessWidget {
  const CashbookScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Cashbook & Ledger')),
        body: const EmptyState(title: 'Opening, inflows, outflows, closing balance'),
      );
}

class ExpenseListScreen extends StatelessWidget {
  const ExpenseListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Expenses')),
        body: const EmptyState(title: 'Group expenses'),
      );
}

class ReconciliationListScreen extends StatelessWidget {
  const ReconciliationListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Reconciliations')),
        body: const EmptyState(title: 'Cashbook reconciliations'),
      );
}

class ApprovalInboxScreen extends ConsumerWidget {
  const ApprovalInboxScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final role = ref.watch(currentGroupProvider)?.role;
    if (role == 'member' || role == 'auditor') {
      return const Scaffold(body: ForbiddenState(requiredRoles: 'owner, treasurer, secretary'));
    }
    return Scaffold(
      appBar: AppBar(title: const Text('Approval Inbox')),
      body: ListTile(
        title: const Text('Pending approvals'),
        onTap: () => context.push('/approvals/latest'),
      ),
    );
  }
}

class ApprovalDetailScreen extends ConsumerWidget {
  const ApprovalDetailScreen({required this.approvalId, super.key});
  final String approvalId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final role = ref.watch(currentGroupProvider)?.role;
    return Scaffold(
      appBar: AppBar(title: const Text('Approval Detail')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: RoleGuard(
          allowedRoles: const {'owner', 'treasurer', 'secretary'},
          currentRole: role,
          child: AppButton(
            label: 'Approve',
            onPressed: () async {
              final ok = await showAppConfirmDialog(
                context,
                title: 'Approve request',
                body: 'Executes the requested financial/governance action.',
              );
              if (ok && context.mounted) {
                await ref.read(apiClientProvider).post<Object?>(
                  '/api/v1/approvals/$approvalId/decide',
                  data: {'decision': 'approve'},
                );
              }
            },
          ),
        ),
      ),
    );
  }
}
