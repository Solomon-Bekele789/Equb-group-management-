import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/l10n/app_localizations.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class AnnouncementListScreen extends StatelessWidget {
  const AnnouncementListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Announcements')),
        body: const EmptyState(title: 'Group announcements'),
      );
}

class AnnouncementDetailScreen extends StatelessWidget {
  const AnnouncementDetailScreen({
    required this.groupId,
    required this.announcementId,
    super.key,
  });
  final String groupId;
  final String announcementId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Announcement')),
        body: const EmptyState(title: 'Announcement & comments'),
      );
}

class MeetingListScreen extends StatelessWidget {
  const MeetingListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Meetings')),
        body: const EmptyState(title: 'Scheduled & held meetings'),
      );
}

class MeetingDetailScreen extends ConsumerWidget {
  const MeetingDetailScreen({required this.groupId, required this.meetingId, super.key});
  final String groupId;
  final String meetingId;

  Future<void> _sendRsvp(BuildContext context, WidgetRef ref, String rsvp) async {
    if (!ref.read(connectivityProvider)) {
      await ref.read(syncServiceProvider).queueOfflineAction(
            actionType: 'meeting_rsvp',
            payload: {'meeting_id': meetingId, 'rsvp': rsvp},
            groupId: groupId,
          );
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(AppLocalizations.of(context).t('common.queuedOffline'))),
        );
      }
      return;
    }
    await ref.read(apiClientProvider).put<Object?>(
      '/api/v1/meetings/$meetingId/rsvp',
      data: {'rsvp': rsvp},
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('Meeting Details')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Wrap(
            spacing: 8,
            children: [
              AppButton(label: 'Going', onPressed: () => _sendRsvp(context, ref, 'going')),
              AppButton(label: 'Maybe', onPressed: () => _sendRsvp(context, ref, 'maybe'), secondary: true),
              AppButton(label: 'Decline', onPressed: () => _sendRsvp(context, ref, 'declined'), secondary: true),
            ],
          ),
        ),
      );
}

class PollListScreen extends StatelessWidget {
  const PollListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Polls & Proposals')),
        body: const EmptyState(title: 'Active polls and proposals'),
      );
}

class PollDetailScreen extends StatelessWidget {
  const PollDetailScreen({required this.groupId, required this.pollId, super.key});
  final String groupId;
  final String pollId;

  @override
  Widget build(BuildContext context) => VoteScreen(groupId: groupId, pollId: pollId);
}

class VoteScreen extends ConsumerWidget {
  const VoteScreen({required this.groupId, required this.pollId, super.key});
  final String groupId;
  final String pollId;

  Future<void> _cast(BuildContext context, WidgetRef ref, String choice) async {
    if (!ref.read(connectivityProvider)) {
      await ref.read(syncServiceProvider).queueOfflineAction(
            actionType: 'vote_cast',
            payload: {'poll_id': pollId, 'choice': choice},
            groupId: groupId,
          );
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(AppLocalizations.of(context).t('common.queuedOffline'))),
        );
      }
      return;
    }
    await ref.read(apiClientProvider).put<Object?>(
      '/api/v1/polls/$pollId/vote',
      data: {'choice': choice},
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
        appBar: AppBar(title: const Text('Vote')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Wrap(
            spacing: 8,
            children: [
              AppButton(label: 'Yes', onPressed: () => _cast(context, ref, 'yes')),
              AppButton(label: 'No', onPressed: () => _cast(context, ref, 'no'), danger: true),
              AppButton(label: 'Abstain', onPressed: () => _cast(context, ref, 'abstain'), secondary: true),
            ],
          ),
        ),
      );
}
