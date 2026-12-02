import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import axe from 'axe-core'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterAll, afterEach, beforeAll, describe, expect, it } from 'vitest'

import calendarVectors from '../../../packages/contracts/test-vectors/calendar.json'
import { DataTable } from '@/components/DataTable'
import { FileUploadField } from '@/components/FileUploadField'
import { ReauthDialog } from '@/components/ReauthDialog'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { AuthProvider } from '@/contexts/AuthContext'
import { ToastProvider } from '@/contexts/ToastContext'
import { ethiopianToGregorianIso, formatCalendarDate, gregorianIsoToEthiopian } from '@/lib/calendar'
import { formatMoney, isValidMoneyString } from '@/lib/money'
import { PaymentDetailPage } from '@/pages/finance/FinancePages'
import { DashboardPage } from '@/pages/rounds/RoundsPages'

const USER_ID = '11111111-1111-1111-1111-111111111111'
const OTHER_USER_ID = '22222222-2222-2222-2222-222222222222'
const GROUP_ID = '33333333-3333-3333-3333-333333333333'
const PAYMENT_ID = '44444444-4444-4444-4444-444444444444'

let activeUserRole: 'member' | 'treasurer' = 'treasurer'
let paymentSubmitter = OTHER_USER_ID
let lastIdempotencyKey: string | null = null

const server = setupServer(
  http.get('/api/v1/me', () =>
    HttpResponse.json({
      id: USER_ID,
      display_name: 'Tester',
      email: 'tester@example.com',
      phone: null,
      phone_verified: false,
      language: 'en',
      calendar: 'gregorian',
      avatar_url: null,
      is_platform_admin: false,
      created_at: '2026-12-01T00:00:00Z',
    }),
  ),
  http.get('/api/v1/me/groups', () =>
    HttpResponse.json([
      {
        group_id: GROUP_ID,
        group_no: 'EQ-000001',
        group_name: 'Selam Equb',
        role: activeUserRole,
        status: 'active',
        member_no: 1,
        payout_position: 1,
      },
    ]),
  ),
  http.get(`/api/v1/groups/${GROUP_ID}/dashboard`, () =>
    HttpResponse.json({
      role: activeUserRole,
      own_next_due_date: '2026-12-10',
      own_next_due_amount: '1000.00',
      own_outstanding_amount: '1000.00',
      own_payout_position: 1,
      own_payout_round_no: 1,
      own_payout_date: '2026-12-10',
      next_payout: {
        round_no: 1,
        recipient_membership_id: null,
        recipient_display_name: 'Member #1',
        recipient_member_no: 1,
        payout_date: '2026-12-10',
        expected_amount: '10000.00',
        status: 'open',
      },
      recent_receipts: [],
    }),
  ),
  http.get(`/api/v1/payments/${PAYMENT_ID}`, () =>
    HttpResponse.json({
      id: PAYMENT_ID,
      group_id: GROUP_ID,
      obligation_id: '66666666-6666-6666-6666-666666666666',
      member_no: 2,
      member_name: 'Abebe',
      amount: '1000.00',
      principal_amount: '0.00',
      penalty_amount: '0.00',
      method: 'bank_transfer',
      paid_on: '2026-12-01',
      reference: 'TXN-001',
      status: 'submitted',
      submitted_by: paymentSubmitter,
      note: null,
      receipt_id: null,
      receipt_no: null,
      document_ids: [],
      created_at: '2026-12-01T09:00:00Z',
    }),
  ),
  http.post(`/api/v1/payments/${PAYMENT_ID}/verify`, ({ request }) => {
    lastIdempotencyKey = request.headers.get('Idempotency-Key')
    return HttpResponse.json({ id: PAYMENT_ID, status: 'verified' })
  }),
)

beforeAll(() => server.listen())
afterEach(() => {
  server.resetHandlers()
  activeUserRole = 'treasurer'
  paymentSubmitter = OTHER_USER_ID
  lastIdempotencyKey = null
})
afterAll(() => server.close())

function renderWithProviders(ui: React.ReactNode, initialRoute = '/') {
  window.localStorage.setItem('equb.access_token', 'fake-jwt')
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <AuthProvider>
          <ReauthDialog />
          <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
        </AuthProvider>
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('Shared contracts & formatting helpers', () => {
  it('matches all Ethiopian <-> Gregorian calendar test vectors', () => {
    for (const v of calendarVectors.vectors) {
      const eth = gregorianIsoToEthiopian(v.gregorian)
      expect(eth).toEqual(v.ethiopian)
      const back = ethiopianToGregorianIso(v.ethiopian.year, v.ethiopian.month, v.ethiopian.day)
      expect(back).toBe(v.gregorian)
    }
    expect(formatCalendarDate('2023-09-12', 'ethiopian', 'en')).toBe('1 Meskerem 2016')
    expect(formatCalendarDate('2023-09-12', 'ethiopian', 'am')).toContain('መስከረም')
  })

  it('validates and formats money strings cleanly', () => {
    expect(isValidMoneyString('1250.50')).toBe(true)
    expect(isValidMoneyString('1250.123')).toBe(false)
    expect(formatMoney('12500.5', 'ETB')).toBe('12,500.50 ETB')
  })
})

describe('Shared UI components & accessibility', () => {
  it('renders DataTable states and StatusBadge cleanly without axe violations', async () => {
    const { container } = render(
      <div>
        <StatusBadge namespace="payment_state" value="paid" />
        <DataTable
          rows={[{ id: '1', name: 'Item One' }]}
          rowKey={(r) => r.id}
          columns={[{ key: 'name', header: 'Name', render: (r) => r.name }]}
        />
      </div>,
    )
    expect(screen.getAllByText('Item One').length).toBeGreaterThan(0)
    const results = await axe.run(container)
    expect(results.violations).toHaveLength(0)
  })

  it('rejects oversized uploads client-side before upload', () => {
    render(<FileUploadField onFileSelected={() => undefined} />)
    const input = document.querySelector('input[type="file"]') as HTMLInputElement
    const bigFile = new File([new Uint8Array(11 * 1024 * 1024)], 'huge.png', {
      type: 'image/png',
    })
    fireEvent.change(input, { target: { files: [bigFile] } })
    expect(screen.getByRole('alert')).toHaveTextContent('10 MB')
  })
})

describe('Feature screens & separation of duties', () => {
  it('renders Dashboard and enforces RoleGuard', async () => {
    activeUserRole = 'member'
    renderWithProviders(
      <div>
        <DashboardPage />
        <RoleGuard roles={['owner', 'treasurer']}>
          <button type="button">Officer Only Button</button>
        </RoleGuard>
      </div>,
    )
    await waitFor(() => {
      expect(screen.getByText('Selam Equb')).toBeInTheDocument()
    })
    expect(screen.queryByText('Officer Only Button')).not.toBeInTheDocument()
  })

  it('disables self-verification and sends Idempotency-Key when treasurer verifies', async () => {
    paymentSubmitter = USER_ID
    const { unmount } = renderWithProviders(
      <Routes>
        <Route path="/payments/:id" element={<PaymentDetailPage />} />
      </Routes>,
      `/payments/${PAYMENT_ID}`,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Verify payment' })).toBeDisabled()
    })
    unmount()

    paymentSubmitter = OTHER_USER_ID
    renderWithProviders(
      <Routes>
        <Route path="/payments/:id" element={<PaymentDetailPage />} />
      </Routes>,
      `/payments/${PAYMENT_ID}`,
    )

    const verifyBtn = await screen.findByRole('button', { name: 'Verify payment' })
    expect(verifyBtn).toBeEnabled()
    fireEvent.click(verifyBtn)

    await waitFor(() => {
      expect(lastIdempotencyKey).not.toBeNull()
    })
  })
})


import { ApprovalDetailPage, PayoutDetailPage } from '@/pages/treasury/TreasuryPages'

describe('Phase 5 Web screens: approvals and payout re-auth', () => {
  it('blocks requester from approving own approval request and opens ReauthDialog on AUTH_REAUTH_REQUIRED', async () => {
    const appId = '77777777-7777-7777-7777-777777777777'
    const payoutId = '88888888-8888-8888-8888-888888888888'

    server.use(
      http.get(`/api/v1/approvals/${appId}`, () =>
        HttpResponse.json({
          id: appId,
          group_id: GROUP_ID,
          action: 'payout_approve',
          subject_type: 'payout',
          subject_id: payoutId,
          payload: { net_amount: '5000.00' },
          requested_by: USER_ID,
          status: 'pending',
          required_count: 1,
          approve_count: 0,
          reject_count: 0,
          reason: null,
          expires_at: '2026-12-10T00:00:00Z',
          created_at: '2026-12-01T00:00:00Z',
        }),
      ),
      http.get(`/api/v1/payouts/${payoutId}`, () =>
        HttpResponse.json({
          id: payoutId,
          round_id: '55555555-5555-5555-5555-555555555555',
          round_no: 1,
          recipient_member_no: 1,
          recipient_name: 'Winner',
          gross_amount: '5000.00',
          deduction_amount: '0.00',
          net_amount: '5000.00',
          status: 'approved',
          paid_on: null,
          method: null,
          created_at: '2026-12-01T00:00:00Z',
        }),
      ),
      http.post(`/api/v1/payouts/${payoutId}/complete`, () =>
        HttpResponse.json(
          {
            code: 'AUTH_REAUTH_REQUIRED',
            message_key: 'errors.auth.reauthRequired',
            message: 'Re-authentication required.',
          },
          { status: 403 },
        ),
      ),
    )

    const { unmount } = renderWithProviders(
      <Routes>
        <Route path="/approvals/:id" element={<ApprovalDetailPage />} />
      </Routes>,
      `/approvals/${appId}`,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Approve' })).toBeDisabled()
    })
    unmount()

    renderWithProviders(
      <Routes>
        <Route path="/payouts/:id" element={<PayoutDetailPage />} />
      </Routes>,
      `/payouts/${payoutId}`,
    )

    const disburseBtn = await screen.findByRole('button', { name: 'Disburse payout' })
    const refInput = document.querySelectorAll('input')[1] as HTMLInputElement
    fireEvent.change(refInput, { target: { value: 'TXN-PAYOUT-1' } })
    fireEvent.click(disburseBtn)
    await waitFor(() => {
      expect(screen.getByText('Confirm your identity')).toBeInTheDocument()
    })
  })
})
