import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { type ReactNode } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AppShell } from '@/components/AppShell'
import { LoadingState } from '@/components/PageState'
import { AuthProvider, useAuth } from '@/contexts/AuthContext'
import { ToastProvider } from '@/contexts/ToastContext'
import { ApiError } from '@/lib/errors'
import {
  ForgotPasswordPage,
  LoginPage,
  RegisterPage,
  ResetPasswordPage,
  VerifyPhonePage,
} from '@/pages/auth/AuthPages'
import {
  ProfileDevicesPage,
  ProfileExportPage,
  ProfilePage,
} from '@/pages/auth/ProfilePages'
import { AdminConsolePage } from '@/pages/admin/AdminPages'
import {
  AnnouncementsPage,
  MeetingDetailPage,
  MeetingsPage,
} from '@/pages/communication/CommunicationPages'
import { PollDetailPage, PollsPage, RuleChangesPage } from '@/pages/communication/GovernancePages'
import {
  ExpensesPage,
  ReconciliationsPage,
} from '@/pages/finance/ExpensesAndReconciliationsPages'
import {
  DocumentsPage,
  LedgerPage,
  PaymentDetailPage,
  PaymentsListPage,
  ReceiptPage,
} from '@/pages/finance/FinancePages'
import {
  ClosurePage,
  NotificationsPage,
  SearchPage,
} from '@/pages/platform/EngagementPages'
import { ReportsPage } from '@/pages/reports/ReportsPage'
import {
  AuditLogsPage,
  GroupCreatePage,
  GroupSettingsPage,
  GroupsListPage,
} from '@/pages/groups/GroupsPage'
import {
  InvitationsPage,
  JoinByCodePage,
  JoinRequestsPage,
  MemberDetailPage,
  MembersPage,
} from '@/pages/members/MembersPage'
import {
  DashboardPage,
  PayoutOrderPage,
  RoundDetailPage,
  RoundsListPage,
  SchedulePage,
} from '@/pages/rounds/RoundsPages'
import {
  ApprovalDetailPage,
  ApprovalsListPage,
  PayoutDetailPage,
  PayoutsListPage,
  PenaltiesPage,
} from '@/pages/treasury/TreasuryPages'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (count, err) => {
        if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
          return false
        }
        return count < 1
      },
    },
  },
})

function RequireAuth({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth()
  if (isLoading) {
    return (
      <div className="mx-auto max-w-4xl p-6">
        <LoadingState />
      </div>
    )
  }
  if (!isAuthenticated) {
    return <Navigate to="/login" replace />
  }
  return <AppShell>{children}</AppShell>
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="/verify-phone" element={<RequireAuth><VerifyPhonePage /></RequireAuth>} />
      <Route path="/profile" element={<RequireAuth><ProfilePage /></RequireAuth>} />
      <Route path="/profile/devices" element={<RequireAuth><ProfileDevicesPage /></RequireAuth>} />
      <Route path="/profile/export" element={<RequireAuth><ProfileExportPage /></RequireAuth>} />

      <Route path="/groups" element={<RequireAuth><GroupsListPage /></RequireAuth>} />
      <Route path="/groups/create" element={<RequireAuth><GroupCreatePage /></RequireAuth>} />
      <Route path="/groups/:groupId/settings" element={<RequireAuth><GroupSettingsPage /></RequireAuth>} />
      <Route path="/settings" element={<RequireAuth><GroupSettingsPage /></RequireAuth>} />
      <Route path="/audit-logs" element={<RequireAuth><AuditLogsPage /></RequireAuth>} />

      <Route path="/members" element={<RequireAuth><MembersPage /></RequireAuth>} />
      <Route path="/members/:id" element={<RequireAuth><MemberDetailPage /></RequireAuth>} />
      <Route path="/invitations" element={<RequireAuth><InvitationsPage /></RequireAuth>} />
      <Route path="/join-requests" element={<RequireAuth><JoinRequestsPage /></RequireAuth>} />
      <Route path="/join/:code" element={<RequireAuth><JoinByCodePage /></RequireAuth>} />

      <Route path="/dashboard" element={<RequireAuth><DashboardPage /></RequireAuth>} />
      <Route path="/payout-order" element={<RequireAuth><PayoutOrderPage /></RequireAuth>} />
      <Route path="/draw" element={<RequireAuth><PayoutOrderPage /></RequireAuth>} />
      <Route path="/rounds" element={<RequireAuth><RoundsListPage /></RequireAuth>} />
      <Route path="/rounds/:id" element={<RequireAuth><RoundDetailPage /></RequireAuth>} />
      <Route path="/schedule" element={<RequireAuth><SchedulePage /></RequireAuth>} />

      <Route path="/payments" element={<RequireAuth><PaymentsListPage /></RequireAuth>} />
      <Route path="/payments/:id" element={<RequireAuth><PaymentDetailPage /></RequireAuth>} />
      <Route path="/receipts/:id" element={<RequireAuth><ReceiptPage /></RequireAuth>} />
      <Route path="/documents" element={<RequireAuth><DocumentsPage /></RequireAuth>} />
      <Route path="/ledger" element={<RequireAuth><LedgerPage /></RequireAuth>} />
      <Route path="/cashbook" element={<RequireAuth><LedgerPage /></RequireAuth>} />

      <Route path="/approvals" element={<RequireAuth><ApprovalsListPage /></RequireAuth>} />
      <Route path="/groups/:groupId/approvals" element={<RequireAuth><ApprovalsListPage /></RequireAuth>} />
      <Route path="/approvals/:id" element={<RequireAuth><ApprovalDetailPage /></RequireAuth>} />
      <Route path="/penalties" element={<RequireAuth><PenaltiesPage /></RequireAuth>} />
      <Route path="/payouts" element={<RequireAuth><PayoutsListPage /></RequireAuth>} />
      <Route path="/payouts/:id" element={<RequireAuth><PayoutDetailPage /></RequireAuth>} />

      <Route path="/expenses" element={<RequireAuth><ExpensesPage /></RequireAuth>} />
      <Route path="/reconciliations" element={<RequireAuth><ReconciliationsPage /></RequireAuth>} />
      <Route path="/reports" element={<RequireAuth><ReportsPage /></RequireAuth>} />
      <Route path="/announcements" element={<RequireAuth><AnnouncementsPage /></RequireAuth>} />
      <Route path="/meetings" element={<RequireAuth><MeetingsPage /></RequireAuth>} />
      <Route path="/meetings/:id" element={<RequireAuth><MeetingDetailPage /></RequireAuth>} />
      <Route path="/polls" element={<RequireAuth><PollsPage /></RequireAuth>} />
      <Route path="/polls/:id" element={<RequireAuth><PollDetailPage /></RequireAuth>} />
      <Route path="/rule-changes" element={<RequireAuth><RuleChangesPage /></RequireAuth>} />
      <Route path="/notifications" element={<RequireAuth><NotificationsPage /></RequireAuth>} />
      <Route path="/search" element={<RequireAuth><SearchPage /></RequireAuth>} />
      <Route path="/closure" element={<RequireAuth><ClosurePage /></RequireAuth>} />
      <Route path="/groups/:groupId/closure" element={<RequireAuth><ClosurePage /></RequireAuth>} />
      <Route path="/admin/*" element={<RequireAuth><AdminConsolePage /></RequireAuth>} />
    </Routes>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <AuthProvider>
          <BrowserRouter>
            <AppRoutes />
          </BrowserRouter>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>
  )
}
