import 'package:equb_app/app/providers.dart';
import 'package:equb_app/core/l10n/app_localizations.dart';
import 'package:equb_app/core/widgets/shared_widgets.dart';
import 'package:equb_app/features/auth/auth_screens.dart';
import 'package:equb_app/features/communication/communication_screens.dart';
import 'package:equb_app/features/dashboard/dashboard_screen.dart';
import 'package:equb_app/features/groups/groups_screens.dart';
import 'package:equb_app/features/members/members_screens.dart';
import 'package:equb_app/features/notifications/notifications_search_screens.dart';
import 'package:equb_app/features/payments/payments_screens.dart';
import 'package:equb_app/features/profile/profile_screens.dart';
import 'package:equb_app/features/reports/reports_screens.dart';
import 'package:equb_app/features/rounds/rounds_screens.dart';
import 'package:equb_app/features/treasury/treasury_screens.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

final appRouterProvider = Provider<GoRouter>((ref) {
  final authState = ref.watch(authProvider);

  return GoRouter(
    initialLocation: '/',
    redirect: (context, state) {
      const publicRoutes = {
        '/login',
        '/register',
        '/forgot-password',
        '/reset-password',
        '/setup-password',
      };
      final path = state.matchedLocation;
      if (!authState.isAuthenticated && !publicRoutes.contains(path)) {
        return '/login';
      }
      if (authState.isAuthenticated && path == '/login') {
        return '/';
      }
      return null;
    },
    routes: [
      GoRoute(path: '/login', builder: (_, __) => const LoginScreen()),
      GoRoute(path: '/register', builder: (_, __) => const RegisterScreen()),
      GoRoute(path: '/forgot-password', builder: (_, __) => const ForgotPasswordScreen()),
      GoRoute(path: '/reset-password', builder: (_, __) => const ResetPasswordScreen()),
      GoRoute(path: '/setup-password', builder: (_, __) => const SetupPasswordScreen()),
      GoRoute(path: '/biometric-setup', builder: (_, __) => const BiometricSetupScreen()),
      ShellRoute(
        builder: (context, state, child) => _MainShellScaffold(child: child),
        routes: [
          GoRoute(path: '/', builder: (_, __) => const DashboardScreen()),
          GoRoute(path: '/groups', builder: (_, __) => const GroupSwitcherScreen()),
          GoRoute(path: '/groups/create', builder: (_, __) => const GroupCreateScreen()),
          GoRoute(
            path: '/groups/:gid',
            builder: (_, s) => GroupDetailScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/settings',
            builder: (_, s) => GroupSettingsScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/closure',
            builder: (_, s) => ClosureChecklistScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/members',
            builder: (_, s) => MemberListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/members/invite',
            builder: (_, s) => InviteScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/members/:mid',
            builder: (_, s) => MemberDetailScreen(
              groupId: s.pathParameters['gid']!,
              memberId: s.pathParameters['mid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/join-requests',
            builder: (_, s) => JoinRequestListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/payout-order',
            builder: (_, s) => PayoutOrderScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/draw',
            builder: (_, s) => DrawResultScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/schedule',
            builder: (_, s) => ScheduleScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/rounds',
            builder: (_, s) => RoundListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/rounds/:rid',
            builder: (_, s) => RoundDetailScreen(
              groupId: s.pathParameters['gid']!,
              roundId: s.pathParameters['rid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/rounds/:rid/obligations',
            builder: (_, s) => ObligationListScreen(
              groupId: s.pathParameters['gid']!,
              roundId: s.pathParameters['rid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/obligations/:oid',
            builder: (_, s) => ObligationDetailScreen(
              groupId: s.pathParameters['gid']!,
              obligationId: s.pathParameters['oid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/obligations/:oid/pay',
            builder: (_, s) => SubmitPaymentScreen(
              groupId: s.pathParameters['gid']!,
              obligationId: s.pathParameters['oid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/payments',
            builder: (_, s) => PaymentListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/payments/:pid',
            builder: (_, s) => PaymentDetailScreen(
              groupId: s.pathParameters['gid']!,
              paymentId: s.pathParameters['pid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/payments/:pid/verify',
            builder: (_, s) => VerifyPaymentScreen(
              groupId: s.pathParameters['gid']!,
              paymentId: s.pathParameters['pid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/receipts/:rid',
            builder: (_, s) => ReceiptScreen(
              groupId: s.pathParameters['gid']!,
              receiptId: s.pathParameters['rid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/documents',
            builder: (_, s) => DocumentListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/documents/:did',
            builder: (_, s) => DocumentDetailScreen(
              groupId: s.pathParameters['gid']!,
              documentId: s.pathParameters['did']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/penalties',
            builder: (_, s) => PenaltyListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/payouts',
            builder: (_, s) => PayoutListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/payouts/:pid',
            builder: (_, s) => PayoutDetailScreen(
              groupId: s.pathParameters['gid']!,
              payoutId: s.pathParameters['pid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/ledger',
            builder: (_, s) => CashbookScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/expenses',
            builder: (_, s) => ExpenseListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/reconciliations',
            builder: (_, s) => ReconciliationListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(path: '/approvals', builder: (_, __) => const ApprovalInboxScreen()),
          GoRoute(
            path: '/approvals/:aid',
            builder: (_, s) => ApprovalDetailScreen(approvalId: s.pathParameters['aid']!),
          ),
          GoRoute(
            path: '/groups/:gid/reports',
            builder: (_, s) => ReportMenuScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/reports/statement',
            builder: (_, s) => MemberStatementScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/announcements',
            builder: (_, s) => AnnouncementListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/announcements/:aid',
            builder: (_, s) => AnnouncementDetailScreen(
              groupId: s.pathParameters['gid']!,
              announcementId: s.pathParameters['aid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/meetings',
            builder: (_, s) => MeetingListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/meetings/:mid',
            builder: (_, s) => MeetingDetailScreen(
              groupId: s.pathParameters['gid']!,
              meetingId: s.pathParameters['mid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/polls',
            builder: (_, s) => PollListScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(
            path: '/groups/:gid/polls/:pid',
            builder: (_, s) => PollDetailScreen(
              groupId: s.pathParameters['gid']!,
              pollId: s.pathParameters['pid']!,
            ),
          ),
          GoRoute(
            path: '/groups/:gid/polls/:pid/vote',
            builder: (_, s) => VoteScreen(
              groupId: s.pathParameters['gid']!,
              pollId: s.pathParameters['pid']!,
            ),
          ),
          GoRoute(path: '/notifications', builder: (_, __) => const NotificationListScreen()),
          GoRoute(
            path: '/groups/:gid/search',
            builder: (_, s) => SearchScreen(groupId: s.pathParameters['gid']!),
          ),
          GoRoute(path: '/profile', builder: (_, __) => const ProfileScreen()),
          GoRoute(path: '/profile/devices', builder: (_, __) => const DeviceListScreen()),
          GoRoute(
            path: '/profile/notification-preferences',
            builder: (_, __) => const NotificationPreferencesScreen(),
          ),
          GoRoute(path: '/profile/sync-issues', builder: (_, __) => const SyncIssuesScreen()),
          GoRoute(
            path: '/join/:code',
            builder: (_, s) => JoinPreviewScreen(code: s.pathParameters['code']!),
          ),
          GoRoute(
            path: '/invite/:code',
            builder: (_, s) => InviteDeepLinkScreen(code: s.pathParameters['code']!),
          ),
        ],
      ),
    ],
  );
});

class _MainShellScaffold extends ConsumerWidget {
  const _MainShellScaffold({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final isOffline = !ref.watch(connectivityProvider);
    final syncStatus = ref.watch(syncStatusProvider);
    final currentGroup = ref.watch(currentGroupProvider);
    final unreadCount = ref.watch(unreadNotificationsProvider);
    final l10n = AppLocalizations.of(context);
    final gid = currentGroup?.groupId;

    return Scaffold(
      body: Column(
        children: [
          OfflineBanner(isOffline: isOffline, pendingCount: syncStatus.queuedCount),
          Expanded(child: child),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        destinations: [
          NavigationDestination(icon: const Icon(Icons.home_outlined), label: l10n.t('nav.dashboard')),
          NavigationDestination(icon: const Icon(Icons.calendar_today_outlined), label: l10n.t('nav.rounds')),
          NavigationDestination(icon: const Icon(Icons.payments_outlined), label: l10n.t('nav.payments')),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: unreadCount > 0,
              label: Text('$unreadCount'),
              child: const Icon(Icons.notifications_outlined),
            ),
            label: l10n.t('nav.approvals'),
          ),
          NavigationDestination(icon: const Icon(Icons.menu), label: l10n.t('nav.more')),
        ],
        onDestinationSelected: (idx) {
          switch (idx) {
            case 0:
              context.go('/');
            case 1:
              context.go(gid != null ? '/groups/$gid/rounds' : '/groups');
            case 2:
              context.go(gid != null ? '/groups/$gid/payments' : '/groups');
            case 3:
              context.go('/approvals');
            case 4:
              context.go('/profile');
          }
        },
      ),
    );
  }
}
