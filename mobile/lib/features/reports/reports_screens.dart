import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class ReportMenuScreen extends StatelessWidget {
  const ReportMenuScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Reports & Statements')),
        body: ListView(
          children: [
            ListTile(
              title: const Text('My statement'),
              onTap: () => context.push('/groups/$groupId/reports/statement'),
            ),
            ListTile(
              title: const Text('Collection report'),
              onTap: () => context.push('/groups/$groupId/ledger'),
            ),
          ],
        ),
      );
}

class MemberStatementScreen extends StatelessWidget {
  const MemberStatementScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('My Statement')),
        body: const EmptyState(title: 'Contributions, payouts, and running balance'),
      );
}
