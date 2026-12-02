import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface NextPayoutInfo {
  round_no: number
  recipient_membership_id: string | null
  recipient_display_name: string | null
  recipient_member_no: number | null
  payout_date: string
  expected_amount: string
  status?: string | null
}

interface OfficerDashboardData {
  role: 'owner' | 'treasurer' | 'secretary' | 'auditor'
  total_members: number
  active_members: number
  current_round_no: number | null
  current_round_status: string | null
  expected_amount_current_round: string
  collected_amount_current_round: string
  total_collected: string
  total_paid_out: string
  ledger_balance: string
  next_three_deadlines: Array<{
    round_no: number
    due_on: string
    grace_ends_on: string
    status: string
  }>
  outstanding_count: number
  outstanding_amount: string
  pending_approvals_count: number
  next_payout: NextPayoutInfo | null
  recent_activity: Array<{
    id: number
    action: string
    entity_type: string
    actor_role: string | null
    created_at: string
  }>
}

interface MemberDashboardData {
  role: 'member'
  own_next_due_date: string | null
  own_next_due_amount: string | null
  own_outstanding_amount: string
  own_payout_position: number | null
  own_payout_round_no: number | null
  own_payout_date: string | null
  next_payout: NextPayoutInfo | null
  recent_receipts: Array<{
    receipt_id: string
    payment_id: string
    receipt_no: string
    amount: string
    issued_at: string
  }>
}

type DashboardData = OfficerDashboardData | MemberDashboardData

interface RoundItem {
  id: string
  round_no: number
  status: string
  opens_on: string
  due_on: string
  grace_ends_on: string
  recipient: { membership_id: string; member_no: number; display_name: string } | null
  total_expected: string
  total_verified: string
  total_outstanding: string
}

interface ObligationItem {
  id: string
  round_id: string
  member_no: number
  display_name: string
  base_amount: string
  penalty_amount: string
  verified_amount: string
  outstanding_amount: string
  status: string
  payment_state: string
  due_on: string
}

export function DashboardPage() {
  const { activeGroupId, activeGroup } = useAuth()
  const { t } = useTranslation()

  const query = useQuery({
    queryKey: ['dashboard', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () => apiClient.get<DashboardData>(`/api/v1/groups/${activeGroupId}/dashboard`),
  })

  if (!activeGroupId) {
    return (
      <EmptyState
        title={t('groups.empty')}
        action={
          <Link to="/groups">
            <Button>{t('nav.groups')}</Button>
          </Link>
        }
      />
    )
  }
  if (query.isLoading) return <LoadingState />
  if (query.isError || !query.data) {
    return <ErrorState onRetry={() => void query.refetch()} />
  }

  const d = query.data
  const groupTitle = activeGroup?.group_name ?? 'Equb'
  const isOfficer = d.role !== 'member'

  if (!isOfficer) {
    const md = d as MemberDashboardData
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h1 className="text-xl font-bold">{groupTitle}</h1>
            <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
              Member #{activeGroup?.member_no ?? '—'}
            </p>
          </div>
          {activeGroup && <StatusBadge namespace="group_status" value={activeGroup.status} />}
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <Card title="My contribution status">
            <div className="space-y-2 text-sm">
              <p>
                Outstanding:{' '}
                <MoneyText value={md.own_outstanding_amount} currency="ETB" className="font-semibold" />
              </p>
              {md.own_next_due_date && (
                <p>
                  Next due: <DateDisplay iso={md.own_next_due_date} />{' '}
                  {md.own_next_due_amount && (
                    <>(<MoneyText value={md.own_next_due_amount} currency="ETB" />)</>
                  )}
                </p>
              )}
              <Link to="/payments" className="inline-block pt-2">
                <Button size="sm">{t('payments.submit')}</Button>
              </Link>
            </div>
          </Card>

          <Card title="My payout turn">
            <div className="space-y-2 text-sm">
              <p>Position: #{md.own_payout_position ?? '—'}</p>
              {md.own_payout_round_no && (
                <p>
                  Round #{md.own_payout_round_no} —{' '}
                  {md.own_payout_date ? <DateDisplay iso={md.own_payout_date} /> : 'Scheduled'}
                </p>
              )}
              {md.next_payout && (
                <p style={{ color: 'var(--color-text-muted)' }}>
                  Next group payout: Round #{md.next_payout.round_no} (
                  {md.next_payout.recipient_display_name ?? 'TBD'}) on{' '}
                  <DateDisplay iso={md.next_payout.payout_date} />
                </p>
              )}
            </div>
          </Card>
        </div>

        <Card title="Recent receipts">
          {md.recent_receipts.length === 0 ? (
            <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
              No receipts issued yet.
            </p>
          ) : (
            <div className="space-y-2 text-sm">
              {md.recent_receipts.map((r) => (
                <div key={r.receipt_id} className="flex items-center justify-between border-b pb-1.5 last:border-b-0">
                  <Link to={`/receipts/${r.payment_id}`} className="font-mono underline">
                    {r.receipt_no}
                  </Link>
                  <div className="flex items-center gap-3">
                    <MoneyText value={r.amount} />
                    <DateDisplay iso={r.issued_at} />
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    )
  }

  const od = d as OfficerDashboardData
  const expCurr = Number(od.expected_amount_current_round) || 0
  const colCurr = Number(od.collected_amount_current_round) || 0
  const pct = expCurr > 0 ? Math.min(100, Math.round((colCurr / expCurr) * 100)) : 0

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold">{groupTitle}</h1>
          <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
            {od.active_members} / {od.total_members} active members
          </p>
        </div>
        {activeGroup && <StatusBadge namespace="group_status" value={activeGroup.status} />}
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card title="Total collected">
          <MoneyText value={od.total_collected} currency="ETB" className="text-lg font-bold" />
        </Card>
        <Card title="Total paid out">
          <MoneyText value={od.total_paid_out} currency="ETB" className="text-lg font-bold" />
        </Card>
        <Card title="Ledger balance">
          <MoneyText value={od.ledger_balance} currency="ETB" className="text-lg font-bold" />
        </Card>
        <Card title="Pending approvals">
          <Link to="/approvals" className="text-lg font-bold underline">
            {od.pending_approvals_count}
          </Link>
          <p className="text-xs mt-1" style={{ color: 'var(--color-text-muted)' }}>
            {od.outstanding_count} unpaid obligations (<MoneyText value={od.outstanding_amount} />)
          </p>
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card
          title={od.current_round_no ? `Current round #${od.current_round_no}` : 'Current round'}
          actions={
            od.current_round_status ? (
              <StatusBadge namespace="round_status" value={od.current_round_status} />
            ) : null
          }
        >
          <div className="space-y-2 text-sm">
            <p>
              Collected: <MoneyText value={od.collected_amount_current_round} /> /{' '}
              <MoneyText value={od.expected_amount_current_round} /> ({pct}%)
            </p>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
              <div
                className="h-full transition-all"
                style={{ width: `${pct}%`, backgroundColor: 'var(--color-primary)' }}
              />
            </div>
            <Link to="/rounds" className="inline-block pt-1">
              <Button size="sm" variant="secondary">
                {t('nav.rounds')}
              </Button>
            </Link>
          </div>
        </Card>

        <Card title="Next payout & deadlines">
          {od.next_payout ? (
            <div className="space-y-1 text-sm mb-3">
              <p className="font-medium">
                Round #{od.next_payout.round_no}: {od.next_payout.recipient_display_name ?? 'TBD'}
              </p>
              <p>
                Expected: <MoneyText value={od.next_payout.expected_amount} /> on{' '}
                <DateDisplay iso={od.next_payout.payout_date} />
              </p>
            </div>
          ) : (
            <p className="text-sm mb-2" style={{ color: 'var(--color-text-muted)' }}>
              No upcoming payout scheduled.
            </p>
          )}
          {od.next_three_deadlines.length > 0 && (
            <ul className="space-y-1 text-xs" style={{ color: 'var(--color-text-muted)' }}>
              {od.next_three_deadlines.map((dl) => (
                <li key={dl.round_no}>
                  Round #{dl.round_no} due <DateDisplay iso={dl.due_on} /> ({dl.status})
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      {od.recent_activity.length > 0 && (
        <Card title="Recent activity">
          <div className="space-y-1.5 text-xs">
            {od.recent_activity.map((ev) => (
              <div key={ev.id} className="flex items-center justify-between border-b pb-1 last:border-b-0">
                <span>
                  <code>{ev.action}</code> ({ev.entity_type})
                </span>
                <DateDisplay iso={ev.created_at} withTime />
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}

export function PayoutOrderPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const orderQuery = useQuery({
    queryKey: ['payout-order', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<{
        payout_method: string
        entries: Array<{
          membership_id: string
          member_no: number
          display_name: string
          payout_position: number | null
        }>
      }>(`/api/v1/groups/${activeGroupId}/payout-order`),
  })

  const drawMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/groups/${activeGroupId}/draw`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['payout-order', activeGroupId] })
      pushToast('Random draw completed.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <Card
      title={t('nav.payoutOrder')}
      actions={
        <RoleGuard roles={['owner', 'treasurer']}>
          <Button size="sm" onClick={() => drawMutation.mutate()} disabled={drawMutation.isPending}>
            {t('nav.draw')}
          </Button>
        </RoleGuard>
      }
    >
      <DataTable
        rows={orderQuery.data?.entries ?? []}
        rowKey={(e) => e.membership_id}
        isLoading={orderQuery.isLoading}
        columns={[
          { key: 'pos', header: 'Position', render: (e) => e.payout_position ?? 'Unassigned' },
          { key: 'member', header: 'Member', render: (e) => `#${e.member_no} — ${e.display_name}` },
        ]}
      />
    </Card>
  )
}

export function RoundsListPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const qc = useQueryClient()

  const query = useQuery({
    queryKey: ['rounds', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () => apiClient.get<RoundItem[]>(`/api/v1/groups/${activeGroupId}/rounds`),
  })

  const openDueMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/groups/${activeGroupId}/open-due-rounds`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['rounds', activeGroupId] })
      pushToast('Checked and opened due rounds.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.rounds')}</h1>
        <RoleGuard roles={['owner', 'treasurer']}>
          <Button size="sm" onClick={() => openDueMutation.mutate()}>
            Open due rounds
          </Button>
        </RoleGuard>
      </div>
      <DataTable
        rows={query.data ?? []}
        rowKey={(r) => r.id}
        isLoading={query.isLoading}
        onRowClick={(r) => navigate(`/rounds/${r.id}`)}
        columns={[
          { key: 'no', header: 'Round', render: (r) => `Round ${r.round_no}` },
          {
            key: 'status',
            header: 'Status',
            render: (r) => <StatusBadge namespace="round_status" value={r.status} />,
          },
          { key: 'due', header: 'Due date', render: (r) => <DateDisplay iso={r.due_on} /> },
          {
            key: 'recipient',
            header: 'Recipient',
            render: (r) => (r.recipient ? r.recipient.display_name : '—'),
          },
          {
            key: 'verified',
            header: 'Collected',
            align: 'right',
            render: (r) => <MoneyText value={r.total_verified} />,
          },
        ]}
      />
    </div>
  )
}

export function RoundDetailPage() {
  const { id } = useParams()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const roundQuery = useQuery({
    queryKey: ['round', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<RoundItem>(`/api/v1/rounds/${id}`),
  })

  const obsQuery = useQuery({
    queryKey: ['round-obligations', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<ObligationItem[]>(`/api/v1/rounds/${id}/obligations`),
  })

  const openMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/rounds/${id}/open`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['round', id] })
      void qc.invalidateQueries({ queryKey: ['round-obligations', id] })
      pushToast('Round opened.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const closeMutation = useMutation({
    mutationFn: (override: boolean) =>
      apiClient.post(`/api/v1/rounds/${id}/close`, {
        override,
        override_reason: override ? 'Officer override' : null,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['round', id] })
      pushToast('Round closed.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (roundQuery.isLoading) return <LoadingState />
  if (roundQuery.isError || !roundQuery.data) {
    return <ErrorState onRetry={() => void roundQuery.refetch()} />
  }

  const r = roundQuery.data

  return (
    <div className="space-y-6">
      <Card
        title={`Round ${r.round_no}`}
        actions={<StatusBadge namespace="round_status" value={r.status} />}
      >
        <div className="flex flex-wrap gap-6 text-sm">
          <div>Due: <DateDisplay iso={r.due_on} /></div>
          <div>Recipient: {r.recipient?.display_name ?? '—'}</div>
          <div>Collected: <MoneyText value={r.total_verified} /> / <MoneyText value={r.total_expected} /></div>
        </div>
        <RoleGuard roles={['owner', 'treasurer']}>
          <div className="mt-4 flex flex-wrap gap-2">
            {r.status === 'scheduled' && (
              <Button size="sm" onClick={() => openMutation.mutate()}>
                {t('rounds.open')}
              </Button>
            )}
            {r.status === 'open' && (
              <>
                <Button size="sm" onClick={() => closeMutation.mutate(false)}>
                  {t('rounds.close')}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => closeMutation.mutate(true)}>
                  {t('rounds.overrideClose')}
                </Button>
              </>
            )}
          </div>
        </RoleGuard>
      </Card>

      <DataTable
        rows={obsQuery.data ?? []}
        rowKey={(o) => o.id}
        isLoading={obsQuery.isLoading}
        columns={[
          { key: 'member', header: 'Member', render: (o) => `#${o.member_no} — ${o.display_name}` },
          {
            key: 'state',
            header: 'State',
            render: (o) => <StatusBadge namespace="payment_state" value={o.payment_state} />,
          },
          { key: 'base', header: 'Due', align: 'right', render: (o) => <MoneyText value={o.base_amount} /> },
          {
            key: 'out',
            header: 'Remaining',
            align: 'right',
            render: (o) => <MoneyText value={o.outstanding_amount} />,
          },
          {
            key: 'pay',
            header: '',
            render: (o) =>
              o.payment_state !== 'paid' ? (
                <Link to={`/payments?obligationId=${o.id}`}>
                  <Button size="sm" variant="secondary">
                    {t('payments.submit')}
                  </Button>
                </Link>
              ) : null,
          },
        ]}
      />
    </div>
  )
}

export function SchedulePage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()

  const query = useQuery({
    queryKey: ['schedule', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<
        Array<{
          round_id: string
          round_no: number
          status: string
          opens_on: string
          due_on: string
          recipient: { display_name: string } | null
        }>
      >(`/api/v1/groups/${activeGroupId}/schedule`),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <Card title={t('nav.schedule')}>
      <DataTable
        rows={query.data ?? []}
        rowKey={(s) => s.round_id}
        isLoading={query.isLoading}
        columns={[
          { key: 'no', header: 'Round', render: (s) => `Round ${s.round_no}` },
          {
            key: 'status',
            header: 'Status',
            render: (s) => <StatusBadge namespace="round_status" value={s.status} />,
          },
          { key: 'opens', header: 'Opens', render: (s) => <DateDisplay iso={s.opens_on} /> },
          { key: 'due', header: 'Due', render: (s) => <DateDisplay iso={s.due_on} /> },
          { key: 'rec', header: 'Recipient', render: (s) => s.recipient?.display_name ?? '—' },
        ]}
      />
    </Card>
  )
}
