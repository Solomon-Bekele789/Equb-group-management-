import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import axe from 'axe-core'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'

import { AuthProvider } from '@/contexts/AuthContext'
import { ToastProvider } from '@/contexts/ToastContext'
import { AdminConsolePage } from '@/pages/admin/AdminPages'
import { AnnouncementsPage, MeetingsPage } from '@/pages/communication/CommunicationPages'
import { PollDetailPage, RuleChangesPage } from '@/pages/communication/GovernancePages'
import {
  ExpensesPage,
  ReconciliationsPage,
} from '@/pages/finance/ExpensesAndReconciliationsPages'
import { GroupSettingsPage } from '@/pages/groups/GroupsPage'
import {
  ClosurePage,
  NotificationsPage,
  SearchPage,
} from '@/pages/platform/EngagementPages'
import { ReportsPage } from '@/pages/reports/ReportsPage'

const USER_ID = '11111111-1111-1111-1111-111111111111'
const GROUP_ID = '33333333-3333-3333-3333-333333333333'
const POLL_ID = '77777777-7777-7777-7777-777777777777'

let isAdmin = true
let voteIdemKey: string | null = null
let closeIdemKey: string | null = null

const server = setupServer(
  http.get('/api/v1/me', () =>
    HttpResponse.json({
      id: USER_ID,
      display_name: 'Owner',
      email: 'owner@example.com',
      phone: null,
      phone_verified: true,
      language: 'en',
      calendar: 'gregorian',
      avatar_url: null,
      is_platform_admin: isAdmin,
      created_at: '2026-12-01T00:00:00Z',
    }),
  ),
  http.get('/api/v1/me/groups', () =>
    HttpResponse.json([
      {
        group_id: GROUP_ID,
        group_no: 'EQ-000001',
        group_name: 'Unity Equb',
        role: 'owner',
        status: 'active',
        member_no: 1,
        payout_position: 1,
      },
    ]),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}`, () =>
    HttpResponse.json({
      id: GROUP_ID,
      group_no: 'EQ-000001',
      name: 'Unity Equb',
      description: null,
      status: 'draft',
      currency: 'ETB',
      timezone: 'Africa/Addis_Ababa',
      contribution_amount: '1000.00',
      frequency: 'monthly',
      rounds_total: 4,
      start_date: '2026-12-01',
      payout_method: 'fixed_rotation',
    }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/settings`, () =>
    HttpResponse.json({
      group_id: GROUP_ID,
      penalty_enabled: false,
      penalty_type: null,
      penalty_value: null,
      penalty_cap: null,
      penalty_recurring: false,
      allow_partial_payments: true,
      payout_requires_full_collection: true,
      payout_deduction_type: 'none',
      payout_deduction_value: '0.00',
      require_reconciliation_on_close: true,
      reminder_days: [3, 1, 0],
      voting_required_for_rule_changes: true,
      quorum_percent: 50,
      approval_threshold_percent: 50,
      allow_member_join_requests: true,
      sms_enabled: false,
      version: 1,
    }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/approval-policies`, () =>
    HttpResponse.json({
      policies: [
        { action: 'payout_approve', required_count: 1, approver_roles: ['owner', 'treasurer'] },
      ],
    }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/expenses`, () =>
    HttpResponse.json({ items: [], next_cursor: null }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/reconciliations`, () =>
    HttpResponse.json({ items: [], next_cursor: null }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/members`, () =>
    HttpResponse.json({ items: [{ id: USER_ID, member_no: 1, display_name: 'Owner' }], next_cursor: null }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/reports/collection`, () =>
    HttpResponse.json({
      report_type: 'collection',
      group_name: 'Unity Equb',
      currency: 'ETB',
      columns: ['member_name', 'verified_amount'],
      rows: [{ member_name: 'Owner', verified_amount: '1000.00' }],
      summary: { total_verified: '1000.00' },
    }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/announcements`, () =>
    HttpResponse.json({
      items: [
        {
          id: 'ann-1',
          title: 'Monthly collection reminder',
          body: 'Please submit by Friday.',
          pinned: true,
          published_at: '2026-12-01T09:00:00Z',
        },
      ],
      next_cursor: null,
    }),
  ),
  http.get('/api/v1/announcements/ann-1/comments', () => HttpResponse.json([])),
  http.get(`/api/v1/groups/${GROUP_ID}/meetings`, () => HttpResponse.json([])),
  http.get(`/api/v1/polls/${POLL_ID}`, () =>
    HttpResponse.json({
      id: POLL_ID,
      kind: 'proposal',
      title: 'Extend grace to 4 days',
      description: null,
      status: 'open',
      closes_at: '2026-12-10T10:00:00Z',
      quorum_percent: 50,
      threshold_percent: 50,
      eligible_count: 5,
      result_reason: null,
      options: [],
      my_vote: null,
    }),
  ),
  http.get(`/api/v1/polls/${POLL_ID}/result`, () =>
    HttpResponse.json({
      poll_id: POLL_ID,
      status: 'open',
      eligible_count: 5,
      total_cast: 1,
      quorum_met: false,
      breakdown: { yes: 1, no: 0, abstain: 0 },
    }),
  ),
  http.put(`/api/v1/polls/${POLL_ID}/vote`, ({ request }) => {
    voteIdemKey = request.headers.get('Idempotency-Key')
    return HttpResponse.json({ poll_id: POLL_ID, choice: 'yes' })
  }),
  http.get(`/api/v1/groups/${GROUP_ID}/rule-changes`, () => HttpResponse.json([])),
  http.get('/api/v1/notifications', () => HttpResponse.json({ items: [], next_cursor: null })),
  http.get('/api/v1/me/notification-preferences', () =>
    HttpResponse.json({
      preferences: [{ category: 'contribution_reminder', push: true, sms: true, in_app: true }],
    }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/search`, () =>
    HttpResponse.json({
      query: 'Owner',
      results: { members: [{ type: 'members', id: USER_ID, title: 'Owner', subtitle: '#1' }] },
    }),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/closure-check`, () =>
    HttpResponse.json({
      group_id: GROUP_ID,
      status: 'active',
      can_close: true,
      can_close_with_notes: true,
      ledger_balance: '0.00',
      outstanding_arrears_count: 0,
      outstanding_arrears_amount: '0.00',
      checks: [{ key: 'all_rounds_closed', passed: true, note_allowed: false, detail: 'All rounds closed.' }],
      failing_checks: [],
    }),
  ),
  http.post(`/api/v1/groups/${GROUP_ID}/close`, ({ request }) => {
    closeIdemKey = request.headers.get('Idempotency-Key')
    return HttpResponse.json({ id: 'app-close', action: 'group_close', status: 'pending' })
  }),
  http.get('/api/v1/admin/stats', () =>
    HttpResponse.json({
      total_users: 10,
      active_users: 9,
      disabled_users: 1,
      total_groups: 2,
      active_groups: 2,
      suspended_groups: 0,
      completed_groups: 0,
      archived_groups: 0,
      total_memberships: 18,
    }),
  ),
)

beforeAll(() => server.listen())
afterEach(() => {
  server.resetHandlers()
  isAdmin = true
  voteIdemKey = null
  closeIdemKey = null
})
afterAll(() => server.close())

function renderPage(ui: React.ReactNode, route = '/') {
  window.localStorage.setItem('equb.access_token', 'fake-jwt')
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('Stage 6 Web Phases 6-9', () => {
  it('renders interactive GroupSettings & ApprovalPolicies editor in draft mode', async () => {
    const { container } = renderPage(<GroupSettingsPage />)
    expect(await screen.findByText('Approval policies')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save group rules' })).toBeInTheDocument()
    const results = await axe.run(container)
    expect(results.violations).toHaveLength(0)
  })

  it('renders Expenses, Reconciliations, and Reports pages cleanly', async () => {
    const { unmount } = renderPage(<ExpensesPage />)
    expect(await screen.findByText('Record expense')).toBeInTheDocument()
    unmount()

    const r2 = renderPage(<ReconciliationsPage />)
    expect(await screen.findByText('New reconciliation')).toBeInTheDocument()
    r2.unmount()

    renderPage(<ReportsPage />)
    expect((await screen.findAllByText('1000.00')).length).toBeGreaterThan(0)
  })

  it('renders Announcements, Meetings, RuleChanges and sends Idempotency-Key on Poll vote', async () => {
    const r1 = renderPage(<AnnouncementsPage />)
    expect(await screen.findByText('[Pinned] Monthly collection reminder')).toBeInTheDocument()
    r1.unmount()

    const r2 = renderPage(<MeetingsPage />)
    expect(await screen.findByText('Schedule meeting')).toBeInTheDocument()
    r2.unmount()

    const r3 = renderPage(<RuleChangesPage />)
    expect(await screen.findByText('Rule changes')).toBeInTheDocument()
    r3.unmount()

    renderPage(
      <Routes>
        <Route path="/polls/:id" element={<PollDetailPage />} />
      </Routes>,
      `/polls/${POLL_ID}`,
    )
    const yesBtn = await screen.findByRole('button', { name: 'YES' })
    fireEvent.click(yesBtn)
    await waitFor(() => {
      expect(voteIdemKey).not.toBeNull()
    })
  })

  it('renders Notifications preferences, Search hits, Closure checklist with Idempotency-Key, and Admin console', async () => {
    const r1 = renderPage(<NotificationsPage />)
    expect(await screen.findByText('contribution_reminder')).toBeInTheDocument()
    r1.unmount()

    const r2 = renderPage(<SearchPage />, '/search?q=Owner')
    expect(await screen.findByText('#1')).toBeInTheDocument()
    r2.unmount()

    const r3 = renderPage(<ClosurePage />)
    const closeBtn = await screen.findByRole('button', { name: 'Request group closure' })
    fireEvent.click(closeBtn)
    await waitFor(() => {
      expect(closeIdemKey).not.toBeNull()
    })
    r3.unmount()

    const { container } = renderPage(<AdminConsolePage />)
    expect(await screen.findByText('9 active / 10')).toBeInTheDocument()
    const results = await axe.run(container)
    expect(results.violations).toHaveLength(0)
  })
})
