/* Generated from packages/contracts/openapi.json via scripts/generate_api_types.mjs */

export interface paths {
  '/api/v1/admin/app-config': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['AppConfigItemResponse'])[] } }
        }
      }
  }
  '/api/v1/admin/app-config/{key}': {
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AppConfigItemResponse'] } }
        }
      }
  }
  '/api/v1/admin/feature-flags': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['FeatureFlagResponse'])[] } }
        }
      }
  }
  '/api/v1/admin/feature-flags/{key}': {
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['FeatureFlagResponse'] } }
        }
      }
  }
  '/api/v1/admin/groups': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_AdminGroupItem_'] } }
        }
      }
  }
  '/api/v1/admin/groups/{id}/suspend': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AdminGroupItem'] } }
        }
      }
  }
  '/api/v1/admin/stats': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AdminStatsResponse'] } }
        }
      }
  }
  '/api/v1/admin/users': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_AdminUserItem_'] } }
        }
      }
  }
  '/api/v1/admin/users/{id}/disable': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AdminUserItem'] } }
        }
      }
  }
  '/api/v1/admin/users/{id}/enable': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AdminUserItem'] } }
        }
      }
  }
  '/api/v1/announcement-comments/{comment_id}/hide': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['CommentResponse'] } }
        }
      }
  }
  '/api/v1/announcements/{announcement_id}': {
      delete: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AnnouncementResponse'] } }
        }
      }
  }
  '/api/v1/announcements/{announcement_id}/comments': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['CommentResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['CommentResponse'] } }
        }
      }
  }
  '/api/v1/app-config': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AppConfigResponse'] } }
        }
      }
  }
  '/api/v1/approvals': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_ApprovalRequestResponse_'] } }
        }
      }
  }
  '/api/v1/approvals/{request_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/approvals/{request_id}/cancel': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/approvals/{request_id}/decide': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/audit-logs/{id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AuditLogResponse'] } }
        }
      }
  }
  '/api/v1/documents/{document_id}': {
      delete: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['DocumentResponse'] } }
        }
      }
  }
  '/api/v1/documents/{document_id}/url': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['DocumentUrlResponse'] } }
        }
      }
  }
  '/api/v1/expenses/{expense_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ExpenseResponse'] } }
        }
      }
  }
  '/api/v1/expenses/{expense_id}/cancel': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ExpenseResponse'] } }
        }
      }
  }
  '/api/v1/groups': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/announcements': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_AnnouncementResponse_'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AnnouncementResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/approvals': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_ApprovalRequestResponse_'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/cashbook': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['CashbookSummaryResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/documents': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_DocumentResponse_'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['DocumentResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/expenses': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_ExpenseResponse_'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ExpenseResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/ledger': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_LedgerEntryResponse_'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/ledger/adjustments': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/ledger/opening-balance': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['LedgerEntryResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/ledger/verify-chain': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ChainVerificationResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/meetings': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['MeetingResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/payments': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_PaymentResponse_'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/payouts': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_PayoutResponse_'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/penalties': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_PenaltyResponse_'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/polls': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_PollResponse_'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PollResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reconciliations': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_ReconciliationResponse_'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ReconciliationResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/cashbook': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/collection': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/outstanding': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/payouts': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/punctuality': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/round/{round_no}': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/reports/settlement': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/groups/{group_id}/rule-changes': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['RuleChangeResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['RuleChangeResponse'] } }
        }
      }
  }
  '/api/v1/groups/{group_id}/search': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupSearchResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/activate': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/approval-policies': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalPoliciesResponse'] } }
        }
      }
      put: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalPoliciesResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/archive': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/audit-logs': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AuditLogPage'] } }
        }
      }
  }
  '/api/v1/groups/{id}/close': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/closure-check': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ClosureCheckResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/dashboard': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['OfficerDashboardResponse'] | components['schemas']['MemberDashboardResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/draw': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['DrawResponse'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['DrawResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/invitations': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['InvitationResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['InvitationResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/join-requests': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['JoinRequestResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['JoinRequestResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/members': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['MemberResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/open-due-rounds': {
      post: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['RoundResponse'])[] } }
        }
      }
  }
  '/api/v1/groups/{id}/payout-order': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutOrderResponse'] } }
        }
      }
      put: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutOrderResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/resume': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/rounds': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['RoundResponse'])[] } }
        }
      }
  }
  '/api/v1/groups/{id}/schedule': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['RoundScheduleItem'])[] } }
        }
      }
  }
  '/api/v1/groups/{id}/settings': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupSettingsResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupSettingsResponse'] } }
        }
      }
  }
  '/api/v1/groups/{id}/suspend': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['GroupResponse'] } }
        }
      }
  }
  '/api/v1/health': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['HealthResponse'] } }
        }
      }
  }
  '/api/v1/invitations/{code}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['InvitationPreviewResponse'] } }
        }
      }
  }
  '/api/v1/invitations/{code}/join': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/invitations/{id}': {
      delete: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/join-requests/{id}/approve': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/join-requests/{id}/reject': {
      post: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/ledger/{entry_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['LedgerEntryResponse'] } }
        }
      }
  }
  '/api/v1/ledger/{entry_id}/reverse': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/me': {
      delete: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['UserResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['UserResponse'] } }
        }
      }
  }
  '/api/v1/me/avatar': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['AvatarUploadResponse'] } }
        }
      }
  }
  '/api/v1/me/devices': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['DeviceResponse'] } }
        }
      }
  }
  '/api/v1/me/devices/{token}': {
      delete: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/me/export': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['UserExportData'] } }
        }
      }
  }
  '/api/v1/me/groups': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['UserGroupMembershipResponse'])[] } }
        }
      }
  }
  '/api/v1/me/notification-preferences': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['NotificationPreferencesResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['NotificationPreferencesResponse'] } }
        }
      }
  }
  '/api/v1/me/overview': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['UserOverviewResponse'] } }
        }
      }
  }
  '/api/v1/meetings/{meeting_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingResponse'] } }
        }
      }
  }
  '/api/v1/meetings/{meeting_id}/attendance': {
      put: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['MeetingAttendanceResponse'])[] } }
        }
      }
  }
  '/api/v1/meetings/{meeting_id}/cancel': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingResponse'] } }
        }
      }
  }
  '/api/v1/meetings/{meeting_id}/decisions': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['MeetingDecisionResponse'])[] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingDecisionResponse'] } }
        }
      }
  }
  '/api/v1/meetings/{meeting_id}/minutes': {
      put: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingResponse'] } }
        }
      }
  }
  '/api/v1/meetings/{meeting_id}/rsvp': {
      put: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MeetingAttendanceResponse'] } }
        }
      }
  }
  '/api/v1/members/{id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/members/{id}/financial-summary': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['FinancialSummaryResponse'] } }
        }
      }
  }
  '/api/v1/members/{id}/reinstate': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/members/{id}/remove': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] | components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/members/{id}/replace': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/members/{id}/suspend': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['MemberResponse'] } }
        }
      }
  }
  '/api/v1/members/{member_id}/statement': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/notifications': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['Page_NotificationResponse_'] } }
        }
      }
  }
  '/api/v1/notifications/read-all': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['UnreadCountResponse'] } }
        }
      }
  }
  '/api/v1/notifications/unread-count': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['UnreadCountResponse'] } }
        }
      }
  }
  '/api/v1/notifications/{notification_id}/read': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['NotificationResponse'] } }
        }
      }
  }
  '/api/v1/obligations/{id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ObligationResponse'] } }
        }
      }
  }
  '/api/v1/obligations/{obligation_id}/payments': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PaymentResponse'] } }
        }
      }
  }
  '/api/v1/obligations/{obligation_id}/penalties': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['PenaltyResponse'])[] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PaymentResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PaymentResponse'] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}/documents': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PaymentResponse'] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}/receipt': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ReceiptResponse'] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}/reject': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PaymentResponse'] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}/reverse': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}/verify': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PaymentResponse'] } }
        }
      }
  }
  '/api/v1/payments/{payment_id}/withdraw': {
      post: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/payouts/{payout_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutResponse'] } }
        }
      }
  }
  '/api/v1/payouts/{payout_id}/cancel': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutResponse'] } }
        }
      }
  }
  '/api/v1/payouts/{payout_id}/complete': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutResponse'] } }
        }
      }
  }
  '/api/v1/penalties/{penalty_id}/waive': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/polls/{poll_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PollResponse'] } }
        }
      }
  }
  '/api/v1/polls/{poll_id}/cancel': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PollResponse'] } }
        }
      }
  }
  '/api/v1/polls/{poll_id}/result': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PollResultResponse'] } }
        }
      }
  }
  '/api/v1/polls/{poll_id}/vote': {
      put: {
        responses: {
          200: { content: { 'application/json': components['schemas']['VoteResponse'] } }
        }
      }
  }
  '/api/v1/ready': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ReadyResponse'] } }
        }
      }
  }
  '/api/v1/receipts/{receipt_id}/pdf': {
      get: {
        responses: {
          200: { content: { 'application/json': unknown } }
        }
      }
  }
  '/api/v1/reconciliations/{reconciliation_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ReconciliationResponse'] } }
        }
      }
  }
  '/api/v1/reconciliations/{reconciliation_id}/resolve': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/report-jobs/{job_id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ReportJobResponse'] } }
        }
      }
  }
  '/api/v1/rounds/{id}': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['RoundResponse'] } }
        }
      }
      patch: {
        responses: {
          200: { content: { 'application/json': components['schemas']['RoundResponse'] } }
        }
      }
  }
  '/api/v1/rounds/{id}/close': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['RoundResponse'] } }
        }
      }
  }
  '/api/v1/rounds/{id}/obligations': {
      get: {
        responses: {
          200: { content: { 'application/json': (components['schemas']['ObligationResponse'])[] } }
        }
      }
  }
  '/api/v1/rounds/{id}/open': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['RoundResponse'] } }
        }
      }
  }
  '/api/v1/rounds/{round_id}/payout': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutPreviewResponse'] } }
        }
      }
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['PayoutResponse'] } }
        }
      }
  }
  '/api/v1/rule-changes/{rule_change_id}/apply': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['ApprovalRequestResponse'] } }
        }
      }
  }
  '/api/v1/rule-changes/{rule_change_id}/cancel': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['RuleChangeResponse'] } }
        }
      }
  }
  '/api/v1/sync/changes': {
      post: {
        responses: {
          200: { content: { 'application/json': components['schemas']['SyncChangesResponse'] } }
        }
      }
  }
  '/api/v1/sync/since': {
      get: {
        responses: {
          200: { content: { 'application/json': components['schemas']['SyncSinceResponse'] } }
        }
      }
  }
}

export interface components {
  schemas: {
    'AdminGroupItem': {
      'created_at': string
      'group_no': string
      'id': string
      'member_count': number
      'name': string
      'status': string
    }
    'AdminGroupSuspendRequest': {
      'reason': string
    }
    'AdminStatsResponse': {
      'active_groups': number
      'active_users': number
      'archived_groups': number
      'completed_groups': number
      'disabled_users': number
      'suspended_groups': number
      'total_groups': number
      'total_memberships': number
      'total_users': number
    }
    'AdminUserItem': {
      'created_at': string
      'disabled_at'?: string | null
      'display_name': string
      'id': string
      'is_platform_admin': boolean
      'language': string
      'status': "active" | "disabled"
    }
    'AnnouncementCreateRequest': {
      'body': string
      'notify'?: boolean
      'pinned'?: boolean
      'title': string
    }
    'AnnouncementResponse': {
      'author_id': string
      'body': string
      'created_at': string
      'group_id': string
      'id': string
      'notify': boolean
      'pinned': boolean
      'published_at': string
      'title': string
    }
    'AnnouncementUpdateRequest': {
      'body'?: string | null
      'pinned'?: boolean | null
      'title'?: string | null
    }
    'AppConfigItemResponse': {
      'key': string
      'value': Record<string, unknown>
    }
    'AppConfigPatchRequest': {
      'value': Record<string, unknown>
    }
    'AppConfigResponse': {
      'feature_flags'?: Record<string, unknown>
      'maintenance_message': string | null
      'min_mobile_version': string
    }
    'ApprovalDecideRequest': {
      'comment'?: string | null
      'decision': "approve" | "reject"
    }
    'ApprovalDecisionResponse': {
      'comment'?: string | null
      'decided_at': string
      'decider_user_id': string
      'decision': "approve" | "reject"
      'request_id': string
    }
    'ApprovalPoliciesResponse': {
      'policies': (components['schemas']['ApprovalPolicyItem'])[]
    }
    'ApprovalPoliciesUpdateRequest': {
      'policies': (components['schemas']['ApprovalPolicyItem'])[]
    }
    'ApprovalPolicyItem': {
      'action': string
      'approver_roles': (string)[]
      'required_count': number
    }
    'ApprovalRequestResponse': {
      'action': string
      'approve_count': number
      'created_at': string
      'decisions'?: (components['schemas']['ApprovalDecisionResponse'])[]
      'executed_at'?: string | null
      'expires_at': string
      'group_id': string
      'id': string
      'payload': Record<string, unknown>
      'payload_hash': string
      'reason'?: string | null
      'reject_count': number
      'requested_by': string
      'required_count': number
      'result'?: Record<string, unknown> | null
      'status': "pending" | "approved" | "rejected" | "expired" | "cancelled"
      'subject_id': string
      'subject_type': string
    }
    'AttendanceEntryInput': {
      'membership_id': string
      'status': "present" | "absent" | "excused"
    }
    'AuditLogPage': {
      'has_more'?: boolean
      'items': (components['schemas']['AuditLogResponse'])[]
      'next_cursor'?: string | null
    }
    'AuditLogResponse': {
      'action': string
      'actor_role'?: string | null
      'actor_user_id'?: string | null
      'after'?: Record<string, unknown> | null
      'before'?: Record<string, unknown> | null
      'created_at': string
      'entity_id'?: string | null
      'entity_type': string
      'group_id'?: string | null
      'id': number
      'ip'?: string | null
      'request_id'?: string | null
      'user_agent'?: string | null
    }
    'AvatarUploadResponse': {
      'avatar_url': string
      'document': components['schemas']['DocumentResponse']
    }
    'Body_upload_group_document_api_v1_groups__group_id__documents_post': {
      'file': string
      'kind': "payment_evidence" | "payout_evidence" | "expense_evidence" | "meeting_minutes" | "group_agreement"
    }
    'Body_upload_my_avatar_api_v1_me_avatar_post': {
      'file': string
    }
    'CashbookSummaryResponse': {
      'by_method': (components['schemas']['MethodBalanceResponse'])[]
      'currency': string
      'entry_count': number
      'group_id': string
      'net_balance': string
      'total_in': string
      'total_out': string
    }
    'ChainVerificationResponse': {
      'entry_count': number
      'group_id': string
      'last_hash': string
      'valid': boolean
    }
    'ClosureCheckItem': {
      'detail': string
      'key': string
      'note_allowed'?: boolean
      'passed': boolean
      'required': boolean
    }
    'ClosureCheckResponse': {
      'can_close': boolean
      'can_close_with_notes': boolean
      'checks': (components['schemas']['ClosureCheckItem'])[]
      'failing_checks': (string)[]
      'group_id': string
      'ledger_balance'?: string
      'outstanding_arrears_amount'?: string
      'outstanding_arrears_count'?: number
      'status': string
    }
    'CommentCreateRequest': {
      'body': string
    }
    'CommentResponse': {
      'announcement_id': string
      'author_id': string
      'body': string
      'created_at': string
      'hidden_at'?: string | null
      'hidden_by'?: string | null
      'id': string
    }
    'DeviceRegisterRequest': {
      'app_version'?: string | null
      'platform': "android" | "ios" | "web"
      'token': string
    }
    'DeviceResponse': {
      'app_version'?: string | null
      'created_at': string
      'id': string
      'last_seen_at'?: string | null
      'platform': string
      'token': string
    }
    'DocumentResponse': {
      'created_at': string
      'group_id'?: string | null
      'id': string
      'kind': string
      'mime': string
      'original_name'?: string | null
      'sha256': string
      'size_bytes': number
      'uploaded_by': string
    }
    'DocumentUrlResponse': {
      'document_id': string
      'expires_at': string
      'expires_in': number
      'url': string
    }
    'DrawResponse': {
      'created_at': string
      'executed_at': string
      'executed_by': string
      'group_id': string
      'id': string
      'result': Record<string, unknown>
      'result_hash': string
    }
    'ExpenseCreateRequest': {
      'amount': number | string
      'category'?: string | null
      'document_ids'?: (string)[]
      'incurred_on': string
      'method': "cash" | "bank_transfer" | "mobile_money"
      'payee'?: string | null
      'title': string
    }
    'ExpenseResponse': {
      'amount': string
      'approval_request_id'?: string | null
      'category'?: string | null
      'created_at': string
      'decided_at'?: string | null
      'decided_by'?: string | null
      'decision_note'?: string | null
      'document_ids'?: (string)[]
      'group_id': string
      'id': string
      'incurred_on': string
      'ledger_entry_id'?: string | null
      'method': string
      'payee'?: string | null
      'requested_by': string
      'status': "pending" | "posted" | "rejected" | "cancelled"
      'title': string
    }
    'FeatureFlagPatchRequest': {
      'config'?: Record<string, unknown> | null
      'enabled'?: boolean | null
    }
    'FeatureFlagResponse': {
      'config'?: Record<string, unknown> | null
      'enabled': boolean
      'key': string
    }
    'FinancialSummaryResponse': {
      'display_name': string
      'member_id': string
      'member_no': number
      'missed_payments_count'?: number
      'outstanding_balance'?: string
      'payout_position'?: number | null
      'role': string
      'status': string
      'total_contributions'?: string
      'total_penalties'?: string
    }
    'GroupCloseRequest': {
      'acknowledgment_note'?: string | null
      'residual_balance_note'?: string | null
    }
    'GroupCreateRequest': {
      'contribution_amount': number | string
      'currency'?: string
      'description'?: string | null
      'due_offset_days'?: number
      'frequency': "weekly" | "biweekly" | "monthly" | "custom_days"
      'grace_days'?: number
      'interval_days'?: number | null
      'name': string
      'payout_method': "fixed_rotation" | "random_draw"
      'rounds_total': number
      'schedule_calendar'?: "gregorian" | "ethiopian"
      'start_date': string
      'timezone'?: string
    }
    'GroupResponse': {
      'activated_at'?: string | null
      'archived_at'?: string | null
      'completed_at'?: string | null
      'contribution_amount': string
      'created_at': string
      'created_by': string
      'currency': string
      'description'?: string | null
      'due_offset_days': number
      'frequency': "weekly" | "biweekly" | "monthly" | "custom_days"
      'grace_days': number
      'group_no': string
      'id': string
      'interval_days'?: number | null
      'name': string
      'payout_method': "fixed_rotation" | "random_draw"
      'rounds_total': number
      'schedule_calendar': "gregorian" | "ethiopian"
      'settings'?: components['schemas']['GroupSettingsResponse'] | null
      'start_date': string
      'status': "draft" | "active" | "suspended" | "completed" | "archived"
      'timezone': string
      'version': number
    }
    'GroupSearchResponse': {
      'query': string
      'results'?: Record<string, unknown>
    }
    'GroupSettingsResponse': {
      'allow_member_join_requests'?: boolean
      'allow_partial_payments'?: boolean
      'approval_threshold_percent'?: number
      'group_id': string
      'payout_deduction_type'?: string
      'payout_deduction_value'?: string
      'payout_requires_full_collection'?: boolean
      'penalty_cap'?: string | null
      'penalty_enabled'?: boolean
      'penalty_recurring'?: boolean
      'penalty_type'?: string | null
      'penalty_value'?: string | null
      'quorum_percent'?: number
      'reminder_days'?: (number)[]
      'require_reconciliation_on_close'?: boolean
      'sms_enabled'?: boolean
      'version': number
      'voting_required_for_rule_changes'?: boolean
    }
    'GroupSettingsUpdateRequest': {
      'allow_member_join_requests'?: boolean | null
      'allow_partial_payments'?: boolean | null
      'approval_threshold_percent'?: number | null
      'payout_deduction_type'?: "none" | "fixed" | "percentage" | null
      'payout_deduction_value'?: number | string | null
      'payout_requires_full_collection'?: boolean | null
      'penalty_cap'?: number | string | null
      'penalty_enabled'?: boolean | null
      'penalty_recurring'?: boolean | null
      'penalty_type'?: "fixed" | "percentage" | null
      'penalty_value'?: number | string | null
      'quorum_percent'?: number | null
      'reminder_days'?: (number)[] | null
      'require_reconciliation_on_close'?: boolean | null
      'sms_enabled'?: boolean | null
      'version': number
      'voting_required_for_rule_changes'?: boolean | null
    }
    'GroupUpdateRequest': {
      'description'?: string | null
      'due_offset_days'?: number | null
      'grace_days'?: number | null
      'name'?: string | null
      'start_date'?: string | null
      'version': number
    }
    'HTTPValidationError': {
      'detail'?: (components['schemas']['ValidationError'])[]
    }
    'HealthResponse': {
      'status'?: string
    }
    'InvitationCreateRequest': {
      'expires_in_days'?: number
      'max_uses'?: number
      'membership_id'?: string | null
      'role_on_join'?: "owner" | "treasurer" | "secretary" | "member" | "auditor"
    }
    'InvitationPreviewResponse': {
      'group_id': string
      'group_name': string
      'member_count': number
      'role_on_join': string
    }
    'InvitationResponse': {
      'code': string
      'created_at': string
      'expires_at'?: string | null
      'group_id': string
      'id': string
      'max_uses'?: number | null
      'membership_id'?: string | null
      'revoked_at'?: string | null
      'role_on_join': string
      'use_count': number
    }
    'JoinRequestCreate': {
      'message'?: string | null
    }
    'JoinRequestRejectRequest': {
      'comment'?: string | null
    }
    'JoinRequestResponse': {
      'created_at': string
      'group_id': string
      'id': string
      'message'?: string | null
      'status': string
      'user_id': string
    }
    'LedgerAdjustmentRequest': {
      'amount': number | string
      'direction': "in" | "out"
      'memo': string
      'method': "cash" | "bank_transfer" | "mobile_money"
      'occurred_on'?: string | null
      'reference'?: string | null
    }
    'LedgerEntryResponse': {
      'amount': string
      'created_at': string
      'created_by': string
      'direction': string
      'entry_hash': string
      'entry_no': number
      'expense_id'?: string | null
      'group_id': string
      'id': string
      'membership_id'?: string | null
      'memo'?: string | null
      'method': string
      'occurred_on': string
      'payment_id'?: string | null
      'payout_id'?: string | null
      'penalty_id'?: string | null
      'prev_hash': string
      'reference'?: string | null
      'reverses_entry_id'?: string | null
      'round_id'?: string | null
      'type': string
    }
    'LedgerReverseRequest': {
      'reason': string
    }
    'MeetingAttendanceRequest': {
      'entries': (components['schemas']['AttendanceEntryInput'])[]
    }
    'MeetingAttendanceResponse': {
      'meeting_id': string
      'membership_id': string
      'recorded_by'?: string | null
      'rsvp'?: string | null
      'status'?: string | null
    }
    'MeetingCreateRequest': {
      'agenda'?: string | null
      'duration_min'?: number | null
      'location'?: string | null
      'online_url'?: string | null
      'scheduled_at': string
      'title': string
    }
    'MeetingDecisionCreateRequest': {
      'poll_id'?: string | null
      'text': string
    }
    'MeetingDecisionResponse': {
      'created_at': string
      'created_by': string
      'id': string
      'meeting_id': string
      'poll_id'?: string | null
      'text': string
    }
    'MeetingMinutesRequest': {
      'minutes': string
      'version': number
    }
    'MeetingResponse': {
      'agenda'?: string | null
      'created_at': string
      'created_by': string
      'duration_min'?: number | null
      'group_id': string
      'id': string
      'location'?: string | null
      'minutes'?: string | null
      'minutes_updated_by'?: string | null
      'online_url'?: string | null
      'scheduled_at': string
      'status': "scheduled" | "held" | "cancelled"
      'title': string
      'version': number
    }
    'MeetingRsvpRequest': {
      'rsvp': "going" | "maybe" | "declined"
    }
    'MeetingUpdateRequest': {
      'agenda'?: string | null
      'duration_min'?: number | null
      'location'?: string | null
      'online_url'?: string | null
      'scheduled_at'?: string | null
      'title'?: string | null
    }
    'MemberDashboardResponse': {
      'next_payout'?: components['schemas']['NextPayoutInfo'] | null
      'own_next_due_amount'?: string | null
      'own_next_due_date'?: string | null
      'own_outstanding_amount'?: string
      'own_payout_date'?: string | null
      'own_payout_position'?: number | null
      'own_payout_round_no'?: number | null
      'recent_receipts'?: (components['schemas']['RecentReceiptItem'])[]
      'role': string
    }
    'MemberRegisterRequest': {
      'display_name': string
      'phone'?: string | null
      'role'?: "owner" | "treasurer" | "secretary" | "member" | "auditor"
    }
    'MemberRemoveRequest': {
      'reason'?: string | null
      'require_approval'?: boolean
      'settle_arrears'?: string | null
    }
    'MemberReplaceRequest': {
      'new_display_name': string
      'new_phone'?: string | null
      'new_user_id'?: string | null
      'transfer_arrears'?: boolean
    }
    'MemberResponse': {
      'created_at': string
      'display_name': string
      'group_id': string
      'id': string
      'joined_at'?: string | null
      'member_no': number
      'payout_position'?: number | null
      'phone'?: string | null
      'role': "owner" | "treasurer" | "secretary" | "member" | "auditor"
      'status': "pending" | "active" | "suspended" | "removed" | "left"
      'user_id'?: string | null
      'version': number
    }
    'MemberUpdateRequest': {
      'display_name'?: string | null
      'phone'?: string | null
      'role'?: "owner" | "treasurer" | "secretary" | "member" | "auditor" | null
      'version': number
    }
    'MethodBalanceResponse': {
      'balance': string
      'method': "cash" | "bank_transfer" | "mobile_money"
      'total_in': string
      'total_out': string
    }
    'NextDeadlineItem': {
      'due_on': string
      'grace_ends_on': string
      'round_no': number
      'status': string
    }
    'NextPayoutInfo': {
      'expected_amount': string
      'payout_date': string
      'recipient_display_name'?: string | null
      'recipient_member_no'?: number | null
      'recipient_membership_id'?: string | null
      'round_no': number
      'status'?: string | null
    }
    'NotificationPreferenceItem': {
      'category': string
      'in_app'?: boolean
      'push'?: boolean
      'sms'?: boolean
    }
    'NotificationPreferencesResponse': {
      'preferences': (components['schemas']['NotificationPreferenceItem'])[]
    }
    'NotificationPreferencesUpdateRequest': {
      'preferences': (components['schemas']['NotificationPreferenceItem'])[]
    }
    'NotificationResponse': {
      'category': string
      'created_at': string
      'group_id'?: string | null
      'id': string
      'params': Record<string, unknown>
      'read_at'?: string | null
      'template_key': string
      'type': string
      'user_id': string
    }
    'ObligationResponse': {
      'base_amount': string
      'display_name': string
      'due_on': string
      'grace_ends_on': string
      'group_id': string
      'id': string
      'member_no': number
      'membership_id': string
      'outstanding_amount': string
      'paid_at'?: string | null
      'payment_state': "pending" | "partial" | "paid" | "late" | "overdue" | "cancelled"
      'penalty_amount': string
      'round_id': string
      'round_no': number
      'status': "open" | "paid" | "cancelled"
      'verified_amount': string
      'version': number
    }
    'OfficerDashboardResponse': {
      'active_members': number
      'collected_amount_current_round'?: string
      'current_round_no'?: number | null
      'current_round_status'?: string | null
      'expected_amount_current_round'?: string
      'ledger_balance'?: string
      'next_payout'?: components['schemas']['NextPayoutInfo'] | null
      'next_three_deadlines'?: (components['schemas']['NextDeadlineItem'])[]
      'outstanding_amount'?: string
      'outstanding_count'?: number
      'pending_approvals_count'?: number
      'recent_activity'?: (components['schemas']['RecentActivityItem'])[]
      'role': string
      'total_collected'?: string
      'total_members': number
      'total_paid_out'?: string
    }
    'OpeningBalanceRequest': {
      'amount': number | string
      'memo'?: string | null
      'method': "cash" | "bank_transfer" | "mobile_money"
      'occurred_on'?: string | null
      'reference'?: string | null
    }
    'Page_AdminGroupItem_': {
      'items': (components['schemas']['AdminGroupItem'])[]
      'next_cursor'?: string | null
    }
    'Page_AdminUserItem_': {
      'items': (components['schemas']['AdminUserItem'])[]
      'next_cursor'?: string | null
    }
    'Page_AnnouncementResponse_': {
      'items': (components['schemas']['AnnouncementResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_ApprovalRequestResponse_': {
      'items': (components['schemas']['ApprovalRequestResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_DocumentResponse_': {
      'items': (components['schemas']['DocumentResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_ExpenseResponse_': {
      'items': (components['schemas']['ExpenseResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_LedgerEntryResponse_': {
      'items': (components['schemas']['LedgerEntryResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_NotificationResponse_': {
      'items': (components['schemas']['NotificationResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_PaymentResponse_': {
      'items': (components['schemas']['PaymentResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_PayoutResponse_': {
      'items': (components['schemas']['PayoutResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_PenaltyResponse_': {
      'items': (components['schemas']['PenaltyResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_PollResponse_': {
      'items': (components['schemas']['PollResponse'])[]
      'next_cursor'?: string | null
    }
    'Page_ReconciliationResponse_': {
      'items': (components['schemas']['ReconciliationResponse'])[]
      'next_cursor'?: string | null
    }
    'PaymentLinkDocumentsRequest': {
      'document_ids': (string)[]
    }
    'PaymentRejectRequest': {
      'reason': string
    }
    'PaymentResponse': {
      'amount': string
      'created_at': string
      'document_ids'?: (string)[]
      'group_id': string
      'id': string
      'member_name': string
      'member_no': number
      'membership_id': string
      'method': string
      'note'?: string | null
      'obligation_id': string
      'paid_on': string
      'penalty_amount': string
      'principal_amount': string
      'receipt_id'?: string | null
      'receipt_no'?: string | null
      'recorded_for_member': boolean
      'reference'?: string | null
      'rejected_at'?: string | null
      'rejected_by'?: string | null
      'rejection_reason'?: string | null
      'reversed_at'?: string | null
      'status': "submitted" | "verified" | "rejected" | "reversed"
      'submitted_by': string
      'verified_at'?: string | null
      'verified_by'?: string | null
      'version': number
    }
    'PaymentReverseRequest': {
      'reason': string
    }
    'PaymentSubmitRequest': {
      'amount': number | string
      'document_ids'?: (string)[]
      'method': "cash" | "bank_transfer" | "mobile_money"
      'note'?: string | null
      'paid_on': string
      'recorded_for_member'?: boolean
      'reference'?: string | null
    }
    'PaymentUpdateRequest': {
      'amount'?: number | string | null
      'method'?: "cash" | "bank_transfer" | "mobile_money" | null
      'note'?: string | null
      'paid_on'?: string | null
      'reference'?: string | null
    }
    'PayoutCancelRequest': {
      'reason'?: string | null
    }
    'PayoutCompleteRequest': {
      'document_ids'?: (string)[]
      'method': "cash" | "bank_transfer" | "mobile_money"
      'note'?: string | null
      'paid_on': string
      'reference'?: string | null
    }
    'PayoutOrderItem': {
      'display_name': string
      'member_no': number
      'membership_id': string
      'payout_position'?: number | null
      'phone'?: string | null
    }
    'PayoutOrderResponse': {
      'group_id': string
      'is_complete': boolean
      'order': (components['schemas']['PayoutOrderItem'])[]
      'payout_method': "fixed_rotation" | "random_draw"
    }
    'PayoutOrderUpdateRequest': {
      'member_ids': (string)[]
    }
    'PayoutPrepareRequest': {
      'note'?: string | null
    }
    'PayoutPreviewResponse': {
      'can_prepare': boolean
      'collection_complete': boolean
      'deduction_amount': string
      'deduction_type': string
      'deduction_value': string
      'existing_payout'?: components['schemas']['PayoutResponse'] | null
      'gross_amount': string
      'group_id': string
      'net_amount': string
      'payout_requires_full_collection': boolean
      'recipient_eligible': boolean
      'recipient_member_no'?: number | null
      'recipient_membership_id'?: string | null
      'recipient_name'?: string | null
      'round_id': string
      'round_no': number
      'unpaid_obligations_count': number
    }
    'PayoutResponse': {
      'approval_request_id'?: string | null
      'approved_at'?: string | null
      'completed_at'?: string | null
      'completed_by'?: string | null
      'created_at': string
      'deduction_amount': string
      'document_ids'?: (string)[]
      'gross_amount': string
      'group_id': string
      'id': string
      'method'?: string | null
      'net_amount': string
      'note'?: string | null
      'paid_on'?: string | null
      'prepared_by': string
      'recipient_member_no': number
      'recipient_membership_id': string
      'recipient_name': string
      'reference'?: string | null
      'round_id': string
      'round_no': number
      'status': "pending" | "approved" | "completed" | "cancelled"
      'version': number
    }
    'PenaltyResponse': {
      'amount': string
      'applied_at': string
      'approval_request_id'?: string | null
      'group_id': string
      'id': string
      'obligation_id': string
      'period_key': string
      'reason'?: string | null
      'rule_value': string
      'status': "applied" | "waived"
      'type': "fixed" | "percentage"
      'waived_at'?: string | null
      'waived_by'?: string | null
      'waived_reason'?: string | null
    }
    'PenaltyWaiveRequest': {
      'reason': string
    }
    'PollCreateRequest': {
      'closes_at': string
      'description'?: string | null
      'kind': "poll" | "proposal"
      'options'?: (string)[]
      'proposed_changes'?: Record<string, unknown> | null
      'title': string
    }
    'PollOptionResponse': {
      'id': string
      'label': string
      'sort': number
      'votes_count'?: number
    }
    'PollResponse': {
      'closed_at'?: string | null
      'closes_at': string
      'created_at': string
      'created_by': string
      'description'?: string | null
      'eligible_count': number
      'group_id': string
      'id': string
      'kind': "poll" | "proposal"
      'my_vote'?: Record<string, unknown> | null
      'opens_at': string
      'options'?: (components['schemas']['PollOptionResponse'])[]
      'proposed_changes'?: Record<string, unknown> | null
      'quorum_percent': number
      'result'?: Record<string, unknown> | null
      'result_reason'?: string | null
      'rule_change_id'?: string | null
      'status': "open" | "passed" | "rejected" | "cancelled"
      'threshold_percent': number
      'title': string
    }
    'PollResultResponse': {
      'breakdown'?: Record<string, unknown>
      'eligible_count': number
      'poll_id': string
      'quorum_met': boolean
      'quorum_percent': number
      'result_reason'?: string | null
      'status': "open" | "passed" | "rejected" | "cancelled"
      'threshold_percent': number
      'total_cast': number
    }
    'ReadyResponse': {
      'database': boolean
      'status': string
    }
    'ReceiptResponse': {
      'amount': string
      'currency': string
      'group_id': string
      'group_name': string
      'id': string
      'issued_at': string
      'issued_by': string
      'member_name': string
      'member_no': number
      'method': string
      'paid_on': string
      'payment_id': string
      'penalty_amount': string
      'principal_amount': string
      'receipt_no': string
      'reference'?: string | null
      'round_no': number
    }
    'RecentActivityItem': {
      'action': string
      'actor_role'?: string | null
      'created_at': string
      'entity_type': string
      'id': number
    }
    'RecentReceiptItem': {
      'amount': string
      'issued_at': string
      'payment_id': string
      'receipt_id': string
      'receipt_no': string
    }
    'ReconciliationCreateRequest': {
      'as_of'?: string | null
      'lines': (components['schemas']['ReconciliationLineInput'])[]
      'note'?: string | null
      'round_id'?: string | null
    }
    'ReconciliationLineInput': {
      'counted_amount': number | string
      'method': "cash" | "bank_transfer" | "mobile_money"
    }
    'ReconciliationLineResponse': {
      'counted_amount': string
      'ledger_amount': string
      'method': "cash" | "bank_transfer" | "mobile_money"
    }
    'ReconciliationResolveRequest': {
      'method'?: "cash" | "bank_transfer" | "mobile_money" | null
      'note'?: string | null
      'resolution': "adjustment" | "accept"
    }
    'ReconciliationResponse': {
      'approval_request_id'?: string | null
      'as_of': string
      'counted_total': string
      'created_at': string
      'created_by': string
      'difference': string
      'group_id': string
      'id': string
      'ledger_balance': string
      'lines'?: (components['schemas']['ReconciliationLineResponse'])[]
      'note'?: string | null
      'resolution_entry_id'?: string | null
      'resolved_at'?: string | null
      'resolved_by'?: string | null
      'round_id'?: string | null
      'status': "open" | "matched" | "resolved_adjusted" | "resolved_accepted"
    }
    'ReportJobResponse': {
      'created_at': string
      'document_id'?: string | null
      'download_url'?: string | null
      'error'?: string | null
      'finished_at'?: string | null
      'format': "json" | "pdf" | "xlsx"
      'group_id': string
      'id': string
      'params': Record<string, unknown>
      'requested_by': string
      'status': "queued" | "running" | "completed" | "failed"
      'type': string
    }
    'RoundCloseRequest': {
      'override'?: boolean
      'override_reason'?: string | null
    }
    'RoundRecipient': {
      'display_name': string
      'member_no': number
      'membership_id': string
    }
    'RoundResponse': {
      'close_override'?: boolean
      'closed_at'?: string | null
      'closed_by'?: string | null
      'due_on': string
      'grace_ends_on': string
      'group_id': string
      'id': string
      'obligations_count'?: number
      'opened_at'?: string | null
      'opens_on': string
      'recipient'?: components['schemas']['RoundRecipient'] | null
      'round_no': number
      'rules_snapshot'?: Record<string, unknown> | null
      'status': "scheduled" | "open" | "closed"
      'total_expected'?: string
      'total_outstanding'?: string
      'total_verified'?: string
      'version': number
    }
    'RoundScheduleItem': {
      'due_on': string
      'grace_ends_on': string
      'opens_on': string
      'recipient'?: components['schemas']['RoundRecipient'] | null
      'round_id': string
      'round_no': number
      'status': "scheduled" | "open" | "closed"
    }
    'RoundUpdateRequest': {
      'due_on'?: string | null
      'grace_ends_on'?: string | null
      'opens_on'?: string | null
    }
    'RuleChangeCreateRequest': {
      'changes': Record<string, unknown>
    }
    'RuleChangeResponse': {
      'applied_at'?: string | null
      'applied_by'?: string | null
      'changes': Record<string, unknown>
      'created_at': string
      'effective_from_round_no'?: number | null
      'group_id': string
      'id': string
      'poll_id'?: string | null
      'proposed_by': string
      'status': "pending_application" | "applied" | "cancelled"
    }
    'SearchHit': {
      'id': string
      'subtitle'?: string | null
      'title': string
      'type': string
    }
    'SyncChangeItem': {
      'client_timestamp': string
      'op_id': string
      'payload'?: Record<string, unknown>
      'type': string
    }
    'SyncChangeItemResult': {
      'error_code'?: string | null
      'message'?: string | null
      'op_id': string
      'result'?: Record<string, unknown> | null
      'status': "applied" | "duplicate" | "rejected"
      'type': string
    }
    'SyncChangesRequest': {
      'items': (components['schemas']['SyncChangeItem'])[]
    }
    'SyncChangesResponse': {
      'results': (components['schemas']['SyncChangeItemResult'])[]
    }
    'SyncSinceResponse': {
      'cursor': string
      'server_time': string
      'tombstones'?: (components['schemas']['SyncTombstone'])[]
      'upserts': components['schemas']['SyncUpsertsBundle']
    }
    'SyncTombstone': {
      'deleted_at': string
      'id': string
      'resource_type': string
    }
    'SyncUpsertsBundle': {
      'announcements'?: (Record<string, unknown>)[]
      'groups'?: (Record<string, unknown>)[]
      'meetings'?: (Record<string, unknown>)[]
      'memberships'?: (Record<string, unknown>)[]
      'notifications'?: (Record<string, unknown>)[]
      'obligations'?: (Record<string, unknown>)[]
      'payments'?: (Record<string, unknown>)[]
      'polls'?: (Record<string, unknown>)[]
      'rounds'?: (Record<string, unknown>)[]
    }
    'UnreadCountResponse': {
      'unread_count': number
    }
    'UserExportData': {
      'devices': (components['schemas']['DeviceResponse'])[]
      'exported_at': string
      'memberships': (components['schemas']['UserGroupMembershipResponse'])[]
      'notification_preferences': (components['schemas']['NotificationPreferenceItem'])[]
      'profile': components['schemas']['UserResponse']
    }
    'UserGroupMembershipResponse': {
      'group_id': string
      'group_name': string
      'group_no': string
      'member_no': number
      'payout_position'?: number | null
      'role': string
      'status': string
    }
    'UserOverviewGroupItem': {
      'currency': string
      'group_id': string
      'group_name': string
      'group_no': string
      'next_due_amount'?: string | null
      'next_due_date'?: string | null
      'outstanding_amount'?: string
      'role': string
      'status': string
      'unread_count'?: number
    }
    'UserOverviewResponse': {
      'groups': (components['schemas']['UserOverviewGroupItem'])[]
    }
    'UserResponse': {
      'avatar_url'?: string | null
      'calendar'?: string
      'created_at': string
      'display_name': string
      'email'?: string | null
      'id': string
      'is_platform_admin'?: boolean
      'language'?: string
      'phone'?: string | null
      'phone_verified'?: boolean
    }
    'UserUpdateRequest': {
      'calendar'?: "gregorian" | "ethiopian" | null
      'display_name'?: string | null
      'language'?: "en" | "am" | null
      'phone'?: string | null
    }
    'ValidationError': {
      'ctx'?: Record<string, unknown>
      'input'?: unknown
      'loc': (string | number)[]
      'msg': string
      'type': string
    }
    'VoteCastRequest': {
      'choice'?: "yes" | "no" | "abstain" | null
      'option_id'?: string | null
    }
    'VoteResponse': {
      'cast_at': string
      'changed_at'?: string | null
      'choice'?: "yes" | "no" | "abstain" | null
      'membership_id': string
      'option_id'?: string | null
      'poll_id': string
    }
  }
}
