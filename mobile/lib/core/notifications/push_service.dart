import 'dart:async';

import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';

import '../api/api_client.dart';

class PushChannelSpec {
  const PushChannelSpec({
    required this.id,
    required this.name,
    required this.description,
    required this.importance,
  });

  final String id;
  final String name;
  final String description;
  final Importance importance;
}

class PushService {
  PushService({
    required ApiClient apiClient,
    FlutterLocalNotificationsPlugin? localNotifications,
  })  : _apiClient = apiClient,
        _local = localNotifications ?? FlutterLocalNotificationsPlugin();

  final ApiClient _apiClient;
  final FlutterLocalNotificationsPlugin _local;

  static const List<PushChannelSpec> androidChannels = [
    PushChannelSpec(id: 'reminders', name: 'Contribution Reminders', description: 'Due date reminders', importance: Importance.high),
    PushChannelSpec(id: 'overdue', name: 'Overdue Notices', description: 'Payment overdue alerts', importance: Importance.high),
    PushChannelSpec(id: 'payments', name: 'Payment Updates', description: 'Verification, rejection, receipt', importance: Importance.defaultImportance),
    PushChannelSpec(id: 'payouts', name: 'Payout Updates', description: 'Payout announcements and completion', importance: Importance.high),
    PushChannelSpec(id: 'meetings', name: 'Meeting Reminders', description: 'Meeting schedule and reminders', importance: Importance.defaultImportance),
    PushChannelSpec(id: 'announcements', name: 'Announcements', description: 'Group announcements', importance: Importance.defaultImportance),
    PushChannelSpec(id: 'polls', name: 'Polls and Voting', description: 'New polls and results', importance: Importance.defaultImportance),
    PushChannelSpec(id: 'approvals', name: 'Approval Requests', description: 'Pending approval notifications', importance: Importance.high),
    PushChannelSpec(id: 'general', name: 'General', description: 'Other notifications', importance: Importance.low),
  ];

  Future<void> initializeAndroidChannels() async {
    final androidPlugin = _local.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    if (androidPlugin == null) return;
    for (final ch in androidChannels) {
      await androidPlugin.createNotificationChannel(
        AndroidNotificationChannel(
          ch.id,
          ch.name,
          description: ch.description,
          importance: ch.importance,
        ),
      );
    }
  }

  Future<void> registerDeviceToken({
    required String platform,
    required String appVersion,
  }) async {
    final token = await FirebaseMessaging.instance.getToken();
    if (token == null || token.isEmpty) return;
    await _apiClient.post<Object?>(
      '/api/v1/me/devices',
      data: {'platform': platform, 'token': token, 'app_version': appVersion},
    );
  }

  /// Resolves a push notification data payload into its go_router path per D05 §8.3.
  static String? resolveDeepLink(Map<String, Object?> data) {
    final type = data['type']?.toString() ?? '';
    final gid = data['group_id']?.toString();
    final eid = data['entity_id']?.toString();
    switch (type) {
      case 'contribution.reminder':
      case 'contribution.overdue':
        return gid != null && eid != null ? '/groups/$gid/obligations/$eid' : null;
      case 'payment.submitted':
      case 'payment.verified':
      case 'payment.rejected':
        return gid != null && eid != null ? '/groups/$gid/payments/$eid' : null;
      case 'receipt.issued':
        return gid != null && eid != null ? '/groups/$gid/receipts/$eid' : null;
      case 'penalty.applied':
        return gid != null ? '/groups/$gid/penalties' : null;
      case 'payout.upcoming':
      case 'payout.completed':
        return gid != null && eid != null ? '/groups/$gid/payouts/$eid' : null;
      case 'round.opened':
      case 'round.closed':
        return gid != null && eid != null ? '/groups/$gid/rounds/$eid' : null;
      case 'draw.completed':
        return gid != null ? '/groups/$gid/draw' : null;
      case 'meeting.scheduled':
      case 'meeting.reminder':
        return gid != null && eid != null ? '/groups/$gid/meetings/$eid' : null;
      case 'announcement.posted':
        return gid != null && eid != null ? '/groups/$gid/announcements/$eid' : null;
      case 'poll.opened':
      case 'poll.result':
        return gid != null && eid != null ? '/groups/$gid/polls/$eid' : null;
      case 'approval.requested':
      case 'approval.decided':
        return eid != null ? '/approvals/$eid' : '/approvals';
      case 'member.join_request':
      case 'member.approved':
        return gid != null ? '/groups/$gid/members' : null;
      case 'group.rules_changed':
        return gid != null ? '/groups/$gid/settings' : null;
      case 'reconciliation.difference':
        return gid != null ? '/groups/$gid/reconciliations' : null;
      default:
        return '/notifications';
    }
  }
}
