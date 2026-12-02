import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class PayoutOrderScreen extends StatelessWidget {
  const PayoutOrderScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Payout Order')),
        body: const EmptyState(title: 'Payout turn rotation'),
      );
}

class DrawResultScreen extends StatelessWidget {
  const DrawResultScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Random Draw')),
        body: const EmptyState(title: 'Random draw positions'),
      );
}

class ScheduleScreen extends StatelessWidget {
  const ScheduleScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Contribution Schedule')),
        body: const EmptyState(title: 'Scheduled contribution dates'),
      );
}

class RoundListScreen extends StatelessWidget {
  const RoundListScreen({required this.groupId, super.key});
  final String groupId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Rounds')),
        body: const EmptyState(title: 'Group rounds'),
      );
}

class RoundDetailScreen extends StatelessWidget {
  const RoundDetailScreen({required this.groupId, required this.roundId, super.key});
  final String groupId;
  final String roundId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('Round $roundId')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: AppButton(
            label: 'View obligations',
            onPressed: () => context.push('/groups/$groupId/rounds/$roundId/obligations'),
          ),
        ),
      );
}

class ObligationListScreen extends StatelessWidget {
  const ObligationListScreen({required this.groupId, required this.roundId, super.key});
  final String groupId;
  final String roundId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Obligations')),
        body: const EmptyState(title: 'Round obligations'),
      );
}

class ObligationDetailScreen extends StatelessWidget {
  const ObligationDetailScreen({required this.groupId, required this.obligationId, super.key});
  final String groupId;
  final String obligationId;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Obligation')),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: AppButton(
            label: 'Pay contribution',
            onPressed: () => context.push('/groups/$groupId/obligations/$obligationId/pay'),
          ),
        ),
      );
}
