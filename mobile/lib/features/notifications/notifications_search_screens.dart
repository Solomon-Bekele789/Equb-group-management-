import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/l10n/app_localizations.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class NotificationListScreen extends ConsumerWidget {
  const NotificationListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final currentGroup = ref.watch(currentGroupProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          TextButton(
            onPressed: () async {
              if (!ref.read(connectivityProvider) && currentGroup != null) {
                await ref.read(syncServiceProvider).queueOfflineAction(
                      actionType: 'notifications_read',
                      payload: <String, Object?>{},
                      groupId: currentGroup.groupId,
                    );
                if (context.mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    SnackBar(
                      content: Text(AppLocalizations.of(context).t('common.queuedOffline')),
                    ),
                  );
                }
                return;
              }
              await ref.read(apiClientProvider).post<Object?>('/api/v1/notifications/read-all');
              ref.read(unreadNotificationsProvider.notifier).state = 0;
            },
            child: const Text('Mark all read'),
          ),
        ],
      ),
      body: const EmptyState(title: 'Notifications'),
    );
  }
}

class SearchScreen extends ConsumerStatefulWidget {
  const SearchScreen({required this.groupId, super.key});
  final String groupId;

  @override
  ConsumerState<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends ConsumerState<SearchScreen> {
  final _ctrl = TextEditingController();
  Map<String, Object?> _results = const {};

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  Future<void> _search(String q) async {
    if (q.trim().length < 2) return;
    final resp = await ref.read(apiClientProvider).get<Map<String, Object?>>(
      '/api/v1/groups/${widget.groupId}/search',
      queryParameters: {'q': q.trim()},
    );
    if (mounted) {
      setState(() {
        _results = resp['results'] as Map<String, Object?>? ?? const {};
      });
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Search Equb')),
        body: Column(
          children: [
            Padding(
              padding: const EdgeInsets.all(12),
              child: TextField(
                controller: _ctrl,
                decoration: const InputDecoration(
                  hintText: 'Search (EN / አማ)...',
                  prefixIcon: Icon(Icons.search),
                ),
                onSubmitted: _search,
              ),
            ),
            Expanded(
              child: _results.isEmpty
                  ? const EmptyState(title: 'Type at least 2 characters to search.')
                  : ListView(
                      children: _results.entries
                          .map((e) => ListTile(title: Text(e.key), subtitle: Text(e.value.toString())))
                          .toList(growable: false),
                    ),
            ),
          ],
        ),
      );
}
