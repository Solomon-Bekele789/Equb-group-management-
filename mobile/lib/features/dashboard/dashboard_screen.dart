import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class DashboardScreen extends ConsumerWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final currentGroup = ref.watch(currentGroupProvider);
    final locale = ref.watch(localeProvider).languageCode;
    final calendar = ref.watch(calendarProvider);

    if (currentGroup == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('Equb')),
        body: EmptyState(
          title: 'No group selected',
          description: 'Select an existing Equb group or create a new one.',
          action: AppButton(
            label: 'Open groups',
            onPressed: () => context.go('/groups'),
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(currentGroup.groupName),
        actions: [
          IconButton(
            icon: const Icon(Icons.swap_horiz),
            onPressed: () => context.push('/groups'),
          ),
          IconButton(
            icon: const Icon(Icons.notifications_outlined),
            onPressed: () => context.push('/notifications'),
          ),
        ],
      ),
      body: FutureBuilder<Map<String, Object?>>(
        future: ref
            .read(apiClientProvider)
            .get<Map<String, Object?>>('/api/v1/groups/${currentGroup.groupId}/dashboard'),
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const LoadingSkeleton();
          }
          if (snap.hasError) {
            return ErrorState(
              message: snap.error.toString(),
              onRetry: () => context.go('/'),
            );
          }
          final data = snap.data ?? const {};
          final isOfficer = data['role'] != 'member';
          if (isOfficer) {
            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                StatCard(
                  label: 'Total collected',
                  value: MoneyText(
                    (data['total_collected'] ?? '0.00').toString(),
                    currency: currentGroup.currency,
                    locale: locale,
                  ),
                ),
                StatCard(
                  label: 'Ledger balance',
                  value: MoneyText(
                    (data['ledger_balance'] ?? '0.00').toString(),
                    currency: currentGroup.currency,
                    locale: locale,
                  ),
                  onTap: () => context.push('/groups/${currentGroup.groupId}/ledger'),
                ),
                StatCard(
                  label: 'Pending approvals',
                  value: Text('${data['pending_approvals_count'] ?? 0}'),
                  onTap: () => context.go('/approvals'),
                ),
              ],
            );
          }
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              StatCard(
                label: 'My outstanding balance',
                value: MoneyText(
                  (data['own_outstanding_amount'] ?? '0.00').toString(),
                  currency: currentGroup.currency,
                  locale: locale,
                ),
                onTap: () => context.push('/groups/${currentGroup.groupId}/rounds'),
              ),
              StatCard(
                label: 'Next due date',
                value: DateDisplay(
                  isoDate: (data['own_next_due_date'] ?? '').toString(),
                  calendar: calendar,
                  locale: locale,
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}
