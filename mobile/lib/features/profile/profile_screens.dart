import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authProvider);
    final locale = ref.watch(localeProvider);
    final calendar = ref.watch(calendarProvider);
    final theme = ref.watch(themeProvider);
    final currentGroup = ref.watch(currentGroupProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('Profile & More')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          ListTile(
            title: Text(auth.displayName ?? 'Member'),
            subtitle: Text(auth.email ?? ''),
          ),
          const Divider(),
          SwitchListTile(
            title: Text(locale.languageCode == 'am' ? 'Language: አማርኛ' : 'Language: English'),
            value: locale.languageCode == 'am',
            onChanged: (am) async {
              final next = am ? 'am' : 'en';
              ref.read(localeProvider.notifier).state = Locale(next);
              if (ref.read(connectivityProvider)) {
                await ref.read(apiClientProvider).patch<Object?>(
                  '/api/v1/me',
                  data: {'language': next},
                );
              }
            },
          ),
          SwitchListTile(
            title: Text('Calendar: ${calendar == 'ethiopian' ? 'Ethiopian (EC)' : 'Gregorian (GC)'}'),
            value: calendar == 'ethiopian',
            onChanged: (ec) async {
              final next = ec ? 'ethiopian' : 'gregorian';
              ref.read(calendarProvider.notifier).state = next;
              if (ref.read(connectivityProvider)) {
                await ref.read(apiClientProvider).patch<Object?>(
                  '/api/v1/me',
                  data: {'calendar': next},
                );
              }
            },
          ),
          SwitchListTile(
            title: const Text('Dark theme'),
            value: theme == ThemeMode.dark,
            onChanged: (dark) =>
                ref.read(themeProvider.notifier).state = dark ? ThemeMode.dark : ThemeMode.light,
          ),
          if (currentGroup != null) ...[
            ListTile(
              leading: const Icon(Icons.campaign_outlined),
              title: const Text('Announcements'),
              onTap: () => context.push('/groups/${currentGroup.groupId}/announcements'),
            ),
            ListTile(
              leading: const Icon(Icons.event_outlined),
              title: const Text('Meetings'),
              onTap: () => context.push('/groups/${currentGroup.groupId}/meetings'),
            ),
            ListTile(
              leading: const Icon(Icons.how_to_vote_outlined),
              title: const Text('Polls & proposals'),
              onTap: () => context.push('/groups/${currentGroup.groupId}/polls'),
            ),
            ListTile(
              leading: const Icon(Icons.bar_chart_outlined),
              title: const Text('Reports & statement'),
              onTap: () => context.push('/groups/${currentGroup.groupId}/reports'),
            ),
            ListTile(
              leading: const Icon(Icons.search),
              title: const Text('Search group'),
              onTap: () => context.push('/groups/${currentGroup.groupId}/search'),
            ),
            ListTile(
              leading: const Icon(Icons.sync),
              title: const Text('Sync now'),
              onTap: () async {
                await ref.read(syncServiceProvider).syncGroup(currentGroup.groupId);
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(content: Text('Sync completed.')),
                  );
                }
              },
            ),
          ],
          ListTile(
            leading: const Icon(Icons.devices_outlined),
            title: const Text('Registered devices'),
            onTap: () => context.push('/profile/devices'),
          ),
          ListTile(
            leading: const Icon(Icons.notifications_active_outlined),
            title: const Text('Notification preferences'),
            onTap: () => context.push('/profile/notification-preferences'),
          ),
          ListTile(
            leading: const Icon(Icons.sync_problem_outlined),
            title: const Text('Sync issues'),
            onTap: () => context.push('/profile/sync-issues'),
          ),
          const SizedBox(height: 16),
          AppButton(
            label: 'Sign out',
            danger: true,
            onPressed: () async {
              final ok = await showAppConfirmDialog(
                context,
                title: 'Sign out',
                body: 'Clears your encrypted offline cache and tokens on this device.',
                danger: true,
              );
              if (!ok) return;
              await ref.read(authServiceProvider).signOut();
              ref.read(authProvider.notifier).state = const AuthState();
              if (context.mounted) context.go('/login');
            },
          ),
        ],
      ),
    );
  }
}

class DeviceListScreen extends ConsumerWidget {
  const DeviceListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('Registered Devices')),
        body: const EmptyState(title: 'Managed FCM device tokens'),
      );
}

class NotificationPreferencesScreen extends ConsumerWidget {
  const NotificationPreferencesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('Notification Preferences')),
        body: ListView(
          padding: const EdgeInsets.all(16),
          children: const [
            SwitchListTile(title: Text('Contribution Reminders'), value: true, onChanged: null),
            SwitchListTile(title: Text('Overdue Notices'), value: true, onChanged: null),
            SwitchListTile(title: Text('Payout Updates'), value: true, onChanged: null),
          ],
        ),
      );
}

class SyncIssuesScreen extends ConsumerWidget {
  const SyncIssuesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final db = ref.watch(appDatabaseProvider);
    final rejected = db.rejectedQueueItems();

    return Scaffold(
      appBar: AppBar(title: const Text('Sync Issues')),
      body: rejected.isEmpty
          ? const EmptyState(title: 'No failed offline sync items.')
          : ListView.builder(
              itemCount: rejected.length,
              itemBuilder: (_, idx) {
                final item = rejected[idx];
                return ListTile(
                  title: Text('${item.actionType} (${item.errorCode ?? 'ERROR'})'),
                  subtitle: Text(item.payload.toString()),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      IconButton(
                        icon: const Icon(Icons.refresh),
                        onPressed: () =>
                            ref.read(syncServiceProvider).retryRejectedItem(item.id),
                      ),
                      IconButton(
                        icon: const Icon(Icons.delete_outline),
                        onPressed: () => db.discardQueueItem(item.id),
                      ),
                    ],
                  ),
                );
              },
            ),
    );
  }
}
