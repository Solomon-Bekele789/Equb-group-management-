import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class MemberListScreen extends StatelessWidget {
  const MemberListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('Members'),
          actions: [
            IconButton(
              icon: const Icon(Icons.person_add_outlined),
              onPressed: () => context.push('/groups/$groupId/members/invite'),
            ),
          ],
        ),
        body: const EmptyState(title: 'Group directory'),
      );
}

class MemberDetailScreen extends StatelessWidget {
  const MemberDetailScreen({
    required this.groupId,
    required this.memberId,
    super.key,
  });
  final String groupId;
  final String memberId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('Member $memberId')),
        body: const EmptyState(title: 'Member summary'),
      );
}

class InviteScreen extends StatelessWidget {
  const InviteScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Invite Members')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: AppButton(label: 'Generate invite code', onPressed: () {}),
        ),
      );
}

class JoinRequestListScreen extends StatelessWidget {
  const JoinRequestListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Join Requests')),
        body: const EmptyState(title: 'No pending join requests'),
      );
}

class JoinPreviewScreen extends StatelessWidget {
  const JoinPreviewScreen({required this.code, super.key});
  final String code;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('Join Group ($code)')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: AppButton(label: 'Request to join', onPressed: () => context.go('/')),
        ),
      );
}

class InviteDeepLinkScreen extends StatelessWidget {
  const InviteDeepLinkScreen({required this.code, super.key});
  final String code;

  @override
  Widget build(BuildContext context) => JoinPreviewScreen(code: code);
}
