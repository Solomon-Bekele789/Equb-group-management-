import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { DatePickerField } from '@/components/DatePickerField'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface ApprovalItem {
  id: string
  group_id: string
  action: string
  subject_type: string
  subject_id: string
  payload: Record<string, unknown>
  requested_by: string
  status: string
  required_count: number
  approve_count: number
  reject_count: number
  reason: string | null
  expires_at: string
  created_at: string
}

interface PenaltyItem {
  id: string
  obligation_id: string
  period_key: string
  type: string
  amount: string
  status: string
  applied_at: string
}

interface PayoutItem {
  id: string
  round_id: string
  round_no: number
  recipient_member_no: number
  recipient_name: string
  gross_amount: string
  deduction_amount: string
  net_amount: string
  status: string
  paid_on: string | null
  method: string | null
  created_at: string
}

export function ApprovalsListPage() {
  const { groupId: paramGroupId } = useParams()
  const { t } = useTranslation()
  const navigate = useNavigate()

  const path = paramGroupId ? `/api/v1/groups/${paramGroupId}/approvals` : '/api/v1/approvals'
  const query = useInfiniteQuery({
    queryKey: ['approvals', path],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: ApprovalItem[]; next_cursor: string | null }>(path, {
        query: { cursor: pageParam, limit: 25 },
      }),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const rows = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">{t('nav.approvals')}</h1>
      <DataTable
        rows={rows}
        rowKey={(a) => a.id}
        isLoading={query.isLoading}
        error={query.isError ? extractApiErrorMessage(query.error, t) : null}
        onRetry={() => void query.refetch()}
        hasMore={query.hasNextPage}
        onLoadMore={() => void query.fetchNextPage()}
        onRowClick={(a) => navigate(`/approvals/${a.id}`)}
        columns={[
          { key: 'action', header: 'Action', render: (a) => a.action.replace(/_/g, ' ') },
          {
            key: 'status',
            header: 'Status',
            render: (a) => <StatusBadge namespace="approval_status" value={a.status} />,
          },
          { key: 'votes', header: 'Approvals', render: (a) => `${a.approve_count}/${a.required_count}` },
          { key: 'exp', header: 'Expires', render: (a) => <DateDisplay iso={a.expires_at} /> },
        ]}
      />
    </div>
  )
}

export function ApprovalDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()
  const [rejectOpen, setRejectOpen] = useState(false)

  const query = useQuery({
    queryKey: ['approval', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<ApprovalItem>(`/api/v1/approvals/${id}`),
  })

  const decideMutation = useMutation({
    mutationFn: ({ decision, comment }: { decision: 'approve' | 'reject'; comment?: string }) =>
      apiClient.post(`/api/v1/approvals/${id}/decide`, { decision, comment: comment ?? null }),
    onSuccess: () => {
      setRejectOpen(false)
      void qc.invalidateQueries({ queryKey: ['approval', id] })
      void qc.invalidateQueries({ queryKey: ['approvals'] })
      pushToast('Decision recorded.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (query.isLoading) return <LoadingState />
  if (query.isError || !query.data) return <ErrorState onRetry={() => void query.refetch()} />

  const a = query.data
  const isRequester = user?.id === a.requested_by

  return (
    <div className="space-y-6">
      <Card
        title={a.action.replace(/_/g, ' ')}
        actions={<StatusBadge namespace="approval_status" value={a.status} />}
      >
        <p className="mb-3 text-sm" style={{ color: 'var(--color-text-muted)' }}>
          Progress: {a.approve_count} / {a.required_count} approvals
        </p>
        <pre
          className="mb-4 overflow-auto rounded p-3 text-xs"
          style={{ backgroundColor: 'var(--color-surface-alt)' }}
        >
          {JSON.stringify(a.payload, null, 2)}
        </pre>

        {a.status === 'pending' && (
          <div className="flex gap-2">
            <Button
              disabled={isRequester || decideMutation.isPending}
              title={isRequester ? 'Cannot approve your own request' : undefined}
              onClick={() => decideMutation.mutate({ decision: 'approve' })}
            >
              {t('approvals.approve')}
            </Button>
            <Button
              variant="danger"
              disabled={isRequester || decideMutation.isPending}
              onClick={() => setRejectOpen(true)}
            >
              {t('approvals.reject')}
            </Button>
          </div>
        )}
      </Card>

      <ConfirmDialog
        open={rejectOpen}
        onOpenChange={setRejectOpen}
        title={t('approvals.reject')}
        description="Provide a comment explaining why this request is rejected."
        danger
        requireReason
        minReasonLength={5}
        onConfirm={(comment) => decideMutation.mutateAsync({ decision: 'reject', comment })}
        isPending={decideMutation.isPending}
      />
    </div>
  )
}

export function PenaltiesPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()
  const [waiveId, setWaiveId] = useState<string | null>(null)

  const query = useInfiniteQuery({
    queryKey: ['penalties', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: PenaltyItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/penalties`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const waiveMutation = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) =>
      apiClient.post(`/api/v1/penalties/${id}/waive`, { reason }),
    onSuccess: () => {
      setWaiveId(null)
      void qc.invalidateQueries({ queryKey: ['penalties', activeGroupId] })
      pushToast('Waiver approval requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  const rows = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">{t('nav.penalties')}</h1>
      <DataTable
        rows={rows}
        rowKey={(p) => p.id}
        isLoading={query.isLoading}
        columns={[
          { key: 'period', header: 'Period', render: (p) => p.period_key },
          {
            key: 'status',
            header: 'Status',
            render: (p) => <StatusBadge namespace="penalty_status" value={p.status} />,
          },
          { key: 'amount', header: 'Amount', align: 'right', render: (p) => <MoneyText value={p.amount} /> },
          { key: 'applied', header: 'Applied', render: (p) => <DateDisplay iso={p.applied_at} /> },
          {
            key: 'actions',
            header: '',
            render: (p) =>
              p.status === 'applied' ? (
                <RoleGuard roles={['owner', 'treasurer']}>
                  <Button size="sm" variant="secondary" onClick={() => setWaiveId(p.id)}>
                    {t('penalties.waive')}
                  </Button>
                </RoleGuard>
              ) : null,
          },
        ]}
      />

      <ConfirmDialog
        open={Boolean(waiveId)}
        onOpenChange={(open) => {
          if (!open) setWaiveId(null)
        }}
        title={t('penalties.waive')}
        description="Submit a multi-signature approval request to waive this penalty."
        requireReason
        minReasonLength={10}
        onConfirm={async (reason) => {
          if (waiveId && reason) {
            await waiveMutation.mutateAsync({ id: waiveId, reason })
          }
        }}
        isPending={waiveMutation.isPending}
      />
    </div>
  )
}

export function PayoutsListPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [roundId, setRoundId] = useState('')

  const query = useInfiniteQuery({
    queryKey: ['payouts', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: PayoutItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/payouts`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const prepareMutation = useMutation({
    mutationFn: () => apiClient.post<PayoutItem>(`/api/v1/rounds/${roundId}/payout`, {}),
    onSuccess: (created) => {
      void qc.invalidateQueries({ queryKey: ['payouts', activeGroupId] })
      pushToast('Payout prepared and approval requested.', 'success')
      navigate(`/payouts/${created.id}`)
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  const rows = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.payouts')}</h1>

      <RoleGuard roles={['owner', 'treasurer']}>
        <Card title={t('payouts.prepare')}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (roundId.trim()) prepareMutation.mutate()
            }}
            className="flex flex-wrap gap-3"
          >
            <TextInput
              placeholder="Open Round UUID"
              value={roundId}
              onChange={(e) => setRoundId(e.target.value)}
              className="max-w-sm"
              required
            />
            <Button type="submit" disabled={prepareMutation.isPending}>
              {t('payouts.prepare')}
            </Button>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={rows}
        rowKey={(p) => p.id}
        isLoading={query.isLoading}
        onRowClick={(p) => navigate(`/payouts/${p.id}`)}
        columns={[
          { key: 'round', header: 'Round', render: (p) => `Round ${p.round_no}` },
          {
            key: 'recipient',
            header: 'Recipient',
            render: (p) => `#${p.recipient_member_no} — ${p.recipient_name}`,
          },
          {
            key: 'status',
            header: 'Status',
            render: (p) => <StatusBadge namespace="payout_status" value={p.status} />,
          },
          { key: 'net', header: 'Net Amount', align: 'right', render: (p) => <MoneyText value={p.net_amount} /> },
        ]}
      />
    </div>
  )
}

export function PayoutDetailPage() {
  const { id } = useParams()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [paidOn, setPaidOn] = useState('2026-12-01')
  const [method, setMethod] = useState<'cash' | 'bank_transfer' | 'mobile_money'>('bank_transfer')
  const [reference, setReference] = useState('')

  const query = useQuery({
    queryKey: ['payout', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<PayoutItem>(`/api/v1/payouts/${id}`),
  })

  const completeMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/payouts/${id}/complete`, {
        paid_on: paidOn,
        method,
        reference: reference || null,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['payout', id] })
      pushToast('Payout completed and ledger updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const cancelMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/payouts/${id}/cancel`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['payout', id] })
      pushToast('Payout cancelled.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (query.isLoading) return <LoadingState />
  if (query.isError || !query.data) return <ErrorState onRetry={() => void query.refetch()} />

  const p = query.data

  return (
    <div className="space-y-6">
      <Card
        title={`Payout — Round ${p.round_no} (${p.recipient_name})`}
        actions={<StatusBadge namespace="payout_status" value={p.status} />}
      >
        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Gross</dt>
            <dd><MoneyText value={p.gross_amount} /></dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Deduction</dt>
            <dd><MoneyText value={p.deduction_amount} /></dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Net Disbursement</dt>
            <dd><MoneyText value={p.net_amount} /></dd>
          </div>
        </dl>
      </Card>

      {p.status === 'approved' && (
        <RoleGuard roles={['owner', 'treasurer']}>
          <Card title={t('payouts.complete')}>
            <form
              onSubmit={(e: FormEvent) => {
                e.preventDefault()
                completeMutation.mutate()
              }}
              className="grid gap-4 md:grid-cols-3"
            >
              <FormField label="Paid on">
                <DatePickerField value={paidOn} onChange={setPaidOn} />
              </FormField>
              <FormField label="Method">
                <SelectInput
                  value={method}
                  onChange={(e) =>
                    setMethod(e.target.value as 'cash' | 'bank_transfer' | 'mobile_money')
                  }
                >
                  <option value="bank_transfer">Bank transfer</option>
                  <option value="mobile_money">Mobile money</option>
                  <option value="cash">Cash</option>
                </SelectInput>
              </FormField>
              <FormField label="Reference">
                <TextInput
                  value={reference}
                  onChange={(e) => setReference(e.target.value)}
                  required={method !== 'cash'}
                />
              </FormField>
              <div className="md:col-span-3 flex gap-2">
                <Button type="submit" disabled={completeMutation.isPending}>
                  {t('payouts.complete')}
                </Button>
                <Button
                  variant="danger"
                  onClick={() => cancelMutation.mutate()}
                  disabled={cancelMutation.isPending}
                >
                  {t('payouts.cancel')}
                </Button>
              </div>
            </form>
          </Card>
        </RoleGuard>
      )}
    </div>
  )
}
