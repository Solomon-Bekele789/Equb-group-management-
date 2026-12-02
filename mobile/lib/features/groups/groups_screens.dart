import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class GroupSwitcherScreen extends ConsumerWidget {
  const GroupSwitcherScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('My Equb Groups')),
        floatingActionButton: FloatingActionButton(
          onPressed: () => context.push('/groups/create'),
          child: const Icon(Icons.add),
        ),
        body: FutureBuilder<List<Object?>>(
          future: ref.read(apiClientProvider).get<List<Object?>>('/api/v1/me/groups'),
          builder: (context, snap) {
            if (snap.connectionState == ConnectionState.waiting) {
              return const LoadingSkeleton();
            }
            final items = (snap.data ?? const []).whereType<Map<String, Object?>>().toList();
            if (items.isEmpty) {
              return EmptyState(
                title: 'No Equb groups yet',
                action: AppButton(
                  label: 'Create group',
                  onPressed: () => context.push('/groups/create'),
                ),
              );
            }
            return ListView.builder(
              itemCount: items.length,
              itemBuilder: (_, i) {
                final g = items[i];
                final gid = g['group_id'].toString();
                final name = g['group_name'].toString();
                final role = g['role'].toString();
                final status = g['status'].toString();
                return ListTile(
                  title: Text(name),
                  subtitle: Text('Role: $role'),
                  trailing: StatusBadge(status: status),
                  onTap: () {
                    ref.read(currentGroupProvider.notifier).state =
                        GroupSelection(groupId: gid, groupName: name, role: role);
                    context.go('/groups/$gid');
                  },
                );
              },
            );
          },
        ),
      );
}

class GroupCreateScreen extends StatelessWidget {
  const GroupCreateScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Create Equb Group')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              TextFormField(decoration: const InputDecoration(labelText: 'Group name (3–80)')),
              const SizedBox(height: 12),
              TextFormField(decoration: const InputDecoration(labelText: 'Contribution amount')),
              const SizedBox(height: 18),
              AppButton(label: 'Create group', onPressed: () => context.pop()),
            ],
          ),
        ),
      );
}

class GroupDetailScreen extends ConsumerWidget {
  const GroupDetailScreen({required this.groupId, super.key});

  final String groupId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final role = ref.watch(currentGroupProvider)?.role;
    return Scaffold(
      appBar: AppBar(title: const Text('Group Overview')),
      body: ListView(
        children: [
          ListTile(
            title: const Text('Members'),
            onTap: () => context.push('/groups/$groupId/members'),
          ),
          ListTile(
            title: const Text('Payout Order'),
            onTap: () => context.push('/groups/$groupId/payout-order'),
          ),
          ListTile(
            title: const Text('Schedule & Rounds'),
            onTap: () => context.push('/groups/$groupId/schedule'),
          ),
          ListTile(
            title: const Text('Ledger & Cashbook'),
            onTap: () => context.push('/groups/$groupId/ledger'),
          ),
          RoleGuard(
            allowedRoles: const {'owner'},
            currentRole: role,
            child: Column(
              children: [
                ListTile(
                  title: const Text('Settings'),
                  onTap: () => context.push('/groups/$groupId/settings'),
                ),
                ListTile(
                  title: const Text('Closure Checklist'),
                  onTap: () => context.push('/groups/$groupId/closure'),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class GroupSettingsScreen extends StatelessWidget {
  const GroupSettingsScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Group Settings')),
        body: const EmptyState(title: 'Group rules & settings'),
      );
}

class ClosureChecklistScreen extends ConsumerWidget {
  const ClosureChecklistScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final role = ref.watch(currentGroupProvider)?.role;
    return Scaffold(
      appBar: AppBar(title: const Text('Group Closure Checklist')),
      body: FutureBuilder<Map<String, Object?>>(
        future: ref.read(apiClientProvider).get<Map<String, Object?>>(
              '/api/v1/groups/$groupId/closure-check',
            ),
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const LoadingSkeleton();
          }
          if (snap.hasError) {
            return ErrorState(
              message: snap.error.toString(),
              onRetry: () => context.go('/groups/$groupId'),
            );
          }
          final checks = (snap.data?['checks'] as List<Object?>? ?? const [])
              .whereType<Map<String, Object?>>()
              .toList();
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              for (final c in checks)
                ListTile(
                  title: Text(c['detail'].toString()),
                  trailing: StatusBadge(
                    status: c['passed'] == true ? 'approved' : 'rejected',
                  ),
                ),
              RoleGuard(
                allowedRoles: const {'owner'},
                currentRole: role,
                child: Padding(
                  padding: const EdgeInsets.only(top: 16),
                  child: AppButton(
                    label: 'Request group closure',
                    onPressed: () async {
                      final ok = await showAppConfirmDialog(
                        context,
                        title: 'Close group',
                        body: 'Requests approval to close the cycle and generate the final settlement PDF.',
                      );
                      if (!ok) return;
                      await ref.read(apiClientProvider).post<Object?>(
                        '/api/v1/groups/$groupId/close',
                        data: <String, Object?>{},
                      );
                    },
                  ),
                ),
              ),
            ],
          );
        },
      ),
    );
  }
}
