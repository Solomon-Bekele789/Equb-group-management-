import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { DatePickerField } from '@/components/DatePickerField'
import { FileUploadField } from '@/components/FileUploadField'
import { MoneyInput } from '@/components/MoneyInput'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface PaymentItem {
  id: string
  group_id: string
  obligation_id: string
  member_no: number
  member_name: string
  amount: string
  principal_amount: string
  penalty_amount: string
  method: string
  paid_on: string
  reference: string | null
  status: string
  submitted_by: string
  note: string | null
  receipt_id: string | null
  receipt_no: string | null
  document_ids: string[]
  created_at: string
}

interface DocumentItem {
  id: string
  kind: string
  original_name: string | null
  mime: string
  size_bytes: number
  created_at: string
}

interface LedgerItem {
  id: string
  entry_no: number
  type: string
  direction: string
  amount: string
  method: string
  occurred_on: string
  reference: string | null
  memo: string | null
}

export function PaymentsListPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [searchParams] = useSearchParams()

  const [statusFilter, setStatusFilter] = useState('')
  const [obligationId, setObligationId] = useState(searchParams.get('obligationId') ?? '')
  const [amount, setAmount] = useState('1000.00')
  const [method, setMethod] = useState<'cash' | 'bank_transfer' | 'mobile_money'>('bank_transfer')
  const [paidOn, setPaidOn] = useState('2026-12-01')
  const [reference, setReference] = useState('')
  const [note, setNote] = useState('')
  const [docIds, setDocIds] = useState<string[]>([])

  const paymentsQuery = useInfiniteQuery({
    queryKey: ['payments', activeGroupId, statusFilter],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: PaymentItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/payments`,
        { query: { status: statusFilter || undefined, cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const submitMutation = useMutation({
    mutationFn: () =>
      apiClient.post<PaymentItem>(`/api/v1/obligations/${obligationId}/payments`, {
        amount,
        method,
        paid_on: paidOn,
        reference: reference || null,
        note: note || null,
        document_ids: docIds,
      }),
    onSuccess: (created) => {
      void qc.invalidateQueries({ queryKey: ['payments', activeGroupId] })
      pushToast('Payment submitted.', 'success')
      navigate(`/payments/${created.id}`)
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const handleEvidenceUpload = async (file: File) => {
    if (!activeGroupId) return
    const fd = new FormData()
    fd.append('kind', 'payment_evidence')
    fd.append('file', file)
    try {
      const doc = await apiClient.upload<DocumentItem>(
        `/api/v1/groups/${activeGroupId}/documents`,
        fd,
      )
      setDocIds((prev) => [...prev, doc.id])
      pushToast('Evidence uploaded.', 'success')
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  const rows = paymentsQuery.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.payments')}</h1>
        <SelectInput
          aria-label="Filter payment status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="w-44"
        >
          <option value="">All statuses</option>
          <option value="submitted">Submitted</option>
          <option value="verified">Verified</option>
          <option value="rejected">Rejected</option>
          <option value="reversed">Reversed</option>
        </SelectInput>
      </div>

      <Card title={t('payments.submit')}>
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault()
            submitMutation.mutate()
          }}
          className="grid gap-4 md:grid-cols-3"
        >
          <FormField label="Obligation ID">
            <TextInput
              value={obligationId}
              onChange={(e) => setObligationId(e.target.value)}
              placeholder="Obligation UUID"
              required
            />
          </FormField>
          <FormField label="Amount">
            <MoneyInput value={amount} onChange={(e) => setAmount(e.target.value)} required />
          </FormField>
          <FormField label="Method">
            <SelectInput
              value={method}
              onChange={(e) => setMethod(e.target.value as 'cash' | 'bank_transfer' | 'mobile_money')}
            >
              <option value="bank_transfer">Bank transfer</option>
              <option value="mobile_money">Mobile money</option>
              <option value="cash">Cash</option>
            </SelectInput>
          </FormField>
          <FormField label="Paid on">
            <DatePickerField value={paidOn} onChange={setPaidOn} />
          </FormField>
          <FormField label="Reference">
            <TextInput
              value={reference}
              onChange={(e) => setReference(e.target.value)}
              required={method !== 'cash'}
            />
          </FormField>
          <FormField label="Note">
            <TextInput value={note} onChange={(e) => setNote(e.target.value)} />
          </FormField>
          <div className="md:col-span-2">
            <FileUploadField
              label={`Attach evidence (${docIds.length}/5 attached)`}
              onFileSelected={handleEvidenceUpload}
            />
          </div>
          <div className="flex items-end">
            <Button type="submit" disabled={submitMutation.isPending}>
              {t('payments.submit')}
            </Button>
          </div>
        </form>
      </Card>

      <DataTable
        rows={rows}
        rowKey={(p) => p.id}
        isLoading={paymentsQuery.isLoading}
        error={paymentsQuery.isError ? extractApiErrorMessage(paymentsQuery.error, t) : null}
        onRetry={() => void paymentsQuery.refetch()}
        hasMore={paymentsQuery.hasNextPage}
        onLoadMore={() => void paymentsQuery.fetchNextPage()}
        onRowClick={(p) => navigate(`/payments/${p.id}`)}
        columns={[
          { key: 'member', header: 'Member', render: (p) => `#${p.member_no} — ${p.member_name}` },
          {
            key: 'status',
            header: 'Status',
            render: (p) => <StatusBadge namespace="payment_status" value={p.status} />,
          },
          { key: 'method', header: 'Method', render: (p) => p.method },
          { key: 'paidOn', header: 'Paid On', render: (p) => <DateDisplay iso={p.paid_on} /> },
          { key: 'amount', header: 'Amount', align: 'right', render: (p) => <MoneyText value={p.amount} /> },
        ]}
      />
    </div>
  )
}

export function PaymentDetailPage() {
  const { id } = useParams()
  const { user } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const qc = useQueryClient()

  const [rejectOpen, setRejectOpen] = useState(false)
  const [reverseOpen, setReverseOpen] = useState(false)

  const query = useQuery({
    queryKey: ['payment', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<PaymentItem>(`/api/v1/payments/${id}`),
  })

  const verifyMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/payments/${id}/verify`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['payment', id] })
      pushToast('Payment verified and receipt issued.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const rejectMutation = useMutation({
    mutationFn: (reason?: string) =>
      apiClient.post(`/api/v1/payments/${id}/reject`, { reason: reason ?? '' }),
    onSuccess: () => {
      setRejectOpen(false)
      void qc.invalidateQueries({ queryKey: ['payment', id] })
      pushToast('Payment rejected.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const reverseMutation = useMutation({
    mutationFn: (reason?: string) =>
      apiClient.post(`/api/v1/payments/${id}/reverse`, { reason: reason ?? '' }),
    onSuccess: () => {
      setReverseOpen(false)
      void qc.invalidateQueries({ queryKey: ['payment', id] })
      pushToast('Payment reversal approval requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const withdrawMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/payments/${id}/withdraw`, {}),
    onSuccess: () => {
      pushToast('Payment withdrawn.', 'success')
      navigate('/payments')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (query.isLoading) return <LoadingState />
  if (query.isError || !query.data) return <ErrorState onRetry={() => void query.refetch()} />

  const p = query.data
  const isSubmitter = user?.id === p.submitted_by

  return (
    <div className="space-y-6">
      <Card
        title={`Payment — ${p.member_name}`}
        actions={<StatusBadge namespace="payment_status" value={p.status} />}
      >
        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Amount</dt>
            <dd><MoneyText value={p.amount} /></dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Method / Ref</dt>
            <dd>{p.method} ({p.reference ?? '—'})</dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Paid on</dt>
            <dd><DateDisplay iso={p.paid_on} /></dd>
          </div>
        </dl>

        <div className="mt-6 flex flex-wrap gap-2">
          {p.status === 'submitted' && (
            <RoleGuard roles={['owner', 'treasurer']}>
              <Button
                onClick={() => verifyMutation.mutate()}
                disabled={isSubmitter || verifyMutation.isPending}
                title={isSubmitter ? 'Cannot verify your own submitted payment' : undefined}
              >
                {t('payments.verify')}
              </Button>
              <Button variant="danger" onClick={() => setRejectOpen(true)}>
                {t('payments.reject')}
              </Button>
            </RoleGuard>
          )}
          {p.status === 'submitted' && isSubmitter && (
            <Button variant="secondary" onClick={() => withdrawMutation.mutate()}>
              {t('payments.withdraw')}
            </Button>
          )}
          {p.status === 'verified' && p.receipt_id && (
            <Link to={`/receipts/${p.receipt_id}?paymentId=${p.id}`}>
              <Button variant="secondary">{t('payments.receipt')}</Button>
            </Link>
          )}
          {p.status === 'verified' && (
            <RoleGuard roles={['owner', 'treasurer']}>
              <Button variant="danger" onClick={() => setReverseOpen(true)}>
                {t('payments.reverse')}
              </Button>
            </RoleGuard>
          )}
        </div>
      </Card>

      <ConfirmDialog
        open={rejectOpen}
        onOpenChange={setRejectOpen}
        title={t('payments.reject')}
        description="Provide a reason why this payment cannot be verified."
        danger
        requireReason
        minReasonLength={3}
        onConfirm={(r) => rejectMutation.mutateAsync(r)}
        isPending={rejectMutation.isPending}
      />

      <ConfirmDialog
        open={reverseOpen}
        onOpenChange={setReverseOpen}
        title={t('payments.reverse')}
        description="Submit a multi-signature approval request to reverse this verified payment."
        danger
        requireReason
        minReasonLength={3}
        onConfirm={(r) => reverseMutation.mutateAsync(r)}
        isPending={reverseMutation.isPending}
      />
    </div>
  )
}

export function ReceiptPage() {
  const { id } = useParams()
  const [searchParams] = useSearchParams()
  const paymentId = searchParams.get('paymentId')
  const { t } = useTranslation()
  const { pushToast } = useToast()

  const query = useQuery({
    queryKey: ['receipt', paymentId ?? id],
    enabled: Boolean(paymentId),
    queryFn: () =>
      apiClient.get<{
        id: string
        receipt_no: string
        member_no: number
        member_name: string
        group_name: string
        round_no: number
        amount: string
        principal_amount: string
        penalty_amount: string
        currency: string
        paid_on: string
        method: string
        issued_at: string
      }>(`/api/v1/payments/${paymentId}/receipt`),
  })

  const downloadPdf = async () => {
    try {
      const blob = await apiClient.get<Blob>(`/api/v1/receipts/${id}/pdf`, {
        responseType: 'blob',
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${query.data?.receipt_no ?? 'receipt'}.pdf`
      a.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  return (
    <Card
      title={`Receipt ${query.data?.receipt_no ?? id}`}
      actions={
        <Button size="sm" onClick={() => void downloadPdf()}>
          {t('payments.downloadPdf')}
        </Button>
      }
    >
      {query.isLoading ? (
        <LoadingState />
      ) : query.data ? (
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Member</dt>
            <dd>#{query.data.member_no} — {query.data.member_name}</dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Round</dt>
            <dd>Round {query.data.round_no}</dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Total Paid</dt>
            <dd><MoneyText value={query.data.amount} currency={query.data.currency} /></dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Issued</dt>
            <dd><DateDisplay iso={query.data.issued_at} withTime /></dd>
          </div>
        </dl>
      ) : (
        <p className="text-sm">Click "{t('payments.downloadPdf')}" to download the PDF receipt.</p>
      )}
    </Card>
  )
}

export function DocumentsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()
  const [kind, setKind] = useState('payment_evidence')

  const docsQuery = useInfiniteQuery({
    queryKey: ['documents', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: DocumentItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/documents`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const handleUpload = async (file: File) => {
    if (!activeGroupId) return
    const fd = new FormData()
    fd.append('kind', kind)
    fd.append('file', file)
    try {
      await apiClient.upload(`/api/v1/groups/${activeGroupId}/documents`, fd)
      void qc.invalidateQueries({ queryKey: ['documents', activeGroupId] })
      pushToast('Document uploaded.', 'success')
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  const openSignedUrl = async (docId: string) => {
    try {
      const res = await apiClient.get<{ url: string }>(`/api/v1/documents/${docId}/url`)
      window.open(res.url, '_blank', 'noopener,noreferrer')
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  const deleteMutation = useMutation({
    mutationFn: (docId: string) => apiClient.delete(`/api/v1/documents/${docId}`),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['documents', activeGroupId] })
      pushToast('Document deleted.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  const rows = docsQuery.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.documents')}</h1>
      <Card title={t('documents.upload')}>
        <div className="mb-3 max-w-xs">
          <SelectInput value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="payment_evidence">Payment evidence</option>
            <option value="payout_evidence">Payout evidence</option>
            <option value="meeting_minutes">Meeting minutes</option>
            <option value="group_agreement">Group agreement</option>
          </SelectInput>
        </div>
        <FileUploadField onFileSelected={handleUpload} />
      </Card>

      <DataTable
        rows={rows}
        rowKey={(d) => d.id}
        isLoading={docsQuery.isLoading}
        columns={[
          { key: 'name', header: 'File', render: (d) => d.original_name ?? d.id.slice(0, 8) },
          { key: 'kind', header: 'Kind', render: (d) => d.kind },
          { key: 'date', header: 'Uploaded', render: (d) => <DateDisplay iso={d.created_at} /> },
          {
            key: 'actions',
            header: 'Actions',
            render: (d) => (
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => void openSignedUrl(d.id)}>
                  Download
                </Button>
                <Button size="sm" variant="danger" onClick={() => deleteMutation.mutate(d.id)}>
                  {t('common.actions.delete')}
                </Button>
              </div>
            ),
          },
        ]}
      />
    </div>
  )
}

export function LedgerPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [obAmount, setObAmount] = useState('5000.00')
  const [obMethod, setObMethod] = useState<'cash' | 'bank_transfer' | 'mobile_money'>('cash')
  const [adjDir, setAdjDir] = useState<'in' | 'out'>('in')
  const [adjAmount, setAdjAmount] = useState('100.00')
  const [adjMethod, setAdjMethod] = useState<'cash' | 'bank_transfer' | 'mobile_money'>('cash')
  const [adjMemo, setAdjMemo] = useState('')
  const [reverseTargetId, setReverseTargetId] = useState<string | null>(null)

  const cashbookQuery = useQuery({
    queryKey: ['cashbook', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<{
        currency: string
        total_in: string
        total_out: string
        net_balance: string
        entry_count: number
        by_method: Array<{ method: string; balance: string }>
      }>(`/api/v1/groups/${activeGroupId}/cashbook`),
  })

  const ledgerQuery = useInfiniteQuery({
    queryKey: ['ledger', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: LedgerItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/ledger`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const verifyChainMutation = useMutation({
    mutationFn: () =>
      apiClient.get<{ valid: boolean; entry_count: number }>(
        `/api/v1/groups/${activeGroupId}/ledger/verify-chain`,
      ),
    onSuccess: (res) =>
      pushToast(
        res.valid
          ? `Ledger chain verified intact (${res.entry_count} entries).`
          : 'Ledger chain verification FAILED!',
        res.valid ? 'success' : 'error',
      ),
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const openingMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/ledger/opening-balance`, {
        amount: obAmount,
        method: obMethod,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['cashbook', activeGroupId] })
      void qc.invalidateQueries({ queryKey: ['ledger', activeGroupId] })
      pushToast('Opening balance recorded.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const adjustmentMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/ledger/adjustments`, {
        direction: adjDir,
        amount: adjAmount,
        method: adjMethod,
        memo: adjMemo,
      }),
    onSuccess: () => {
      setAdjMemo('')
      void qc.invalidateQueries({ queryKey: ['approvals'] })
      pushToast('Ledger adjustment approval requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const reverseMutation = useMutation({
    mutationFn: (reason?: string) =>
      apiClient.post(`/api/v1/ledger/${reverseTargetId}/reverse`, {
        reason: reason ?? 'Correction',
      }),
    onSuccess: () => {
      setReverseTargetId(null)
      void qc.invalidateQueries({ queryKey: ['approvals'] })
      pushToast('Ledger reversal approval requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  const entries = ledgerQuery.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.ledger')}</h1>
        <Button size="sm" variant="secondary" onClick={() => verifyChainMutation.mutate()}>
          {t('ledger.verifyChain')}
        </Button>
      </div>

      {cashbookQuery.data && (
        <div className="grid gap-4 sm:grid-cols-4">
          <Card title="Net Balance">
            <MoneyText value={cashbookQuery.data.net_balance} currency={cashbookQuery.data.currency} className="text-lg" />
          </Card>
          {cashbookQuery.data.by_method.map((m) => (
            <Card key={m.method} title={m.method.replace('_', ' ')}>
              <MoneyText value={m.balance} currency={cashbookQuery.data.currency} className="text-lg" />
            </Card>
          ))}
        </div>
      )}

      <RoleGuard roles={['owner']}>
        <Card title={t('ledger.openingBalance')}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              openingMutation.mutate()
            }}
            className="flex flex-wrap items-end gap-3"
          >
            <div className="w-44">
              <MoneyInput value={obAmount} onChange={(e) => setObAmount(e.target.value)} />
            </div>
            <div className="w-44">
              <SelectInput
                value={obMethod}
                onChange={(e) =>
                  setObMethod(e.target.value as 'cash' | 'bank_transfer' | 'mobile_money')
                }
              >
                <option value="cash">Cash</option>
                <option value="bank_transfer">Bank transfer</option>
                <option value="mobile_money">Mobile money</option>
              </SelectInput>
            </div>
            <Button type="submit" disabled={openingMutation.isPending}>
              {t('common.actions.submit')}
            </Button>
          </form>
        </Card>
      </RoleGuard>

      <RoleGuard roles={['owner', 'treasurer']}>
        <Card title={t('ledger.adjustment')}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              adjustmentMutation.mutate()
            }}
            className="grid gap-3 sm:grid-cols-4 items-end"
          >
            <FormField label="Direction">
              <SelectInput
                value={adjDir}
                onChange={(e) => setAdjDir(e.target.value as 'in' | 'out')}
              >
                <option value="in">In (+)</option>
                <option value="out">Out (-)</option>
              </SelectInput>
            </FormField>
            <FormField label="Amount">
              <MoneyInput value={adjAmount} onChange={(e) => setAdjAmount(e.target.value)} />
            </FormField>
            <FormField label="Method">
              <SelectInput
                value={adjMethod}
                onChange={(e) =>
                  setAdjMethod(e.target.value as 'cash' | 'bank_transfer' | 'mobile_money')
                }
              >
                <option value="cash">Cash</option>
                <option value="bank_transfer">Bank transfer</option>
                <option value="mobile_money">Mobile money</option>
              </SelectInput>
            </FormField>
            <FormField label="Reason (10+ chars)">
              <TextInput
                minLength={10}
                required
                value={adjMemo}
                onChange={(e) => setAdjMemo(e.target.value)}
                placeholder="Explain discrepancy..."
              />
            </FormField>
            <div className="sm:col-span-4">
              <Button type="submit" disabled={adjustmentMutation.isPending}>
                {t('common.actions.submit')}
              </Button>
            </div>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={entries}
        rowKey={(e) => e.id}
        isLoading={ledgerQuery.isLoading}
        hasMore={ledgerQuery.hasNextPage}
        onLoadMore={() => void ledgerQuery.fetchNextPage()}
        columns={[
          { key: 'no', header: '#', render: (e) => e.entry_no },
          { key: 'type', header: 'Type', render: (e) => e.type },
          { key: 'dir', header: 'Dir', render: (e) => e.direction.toUpperCase() },
          { key: 'method', header: 'Method', render: (e) => e.method },
          { key: 'date', header: 'Date', render: (e) => <DateDisplay iso={e.occurred_on} /> },
          { key: 'amt', header: 'Amount', align: 'right', render: (e) => <MoneyText value={e.amount} /> },
          {
            key: 'actions',
            header: '',
            render: (e) => (
              <RoleGuard roles={['owner', 'treasurer']}>
                <Button size="sm" variant="secondary" onClick={() => setReverseTargetId(e.id)}>
                  Reverse
                </Button>
              </RoleGuard>
            ),
          },
        ]}
      />

      <ConfirmDialog
        open={reverseTargetId !== null}
        onOpenChange={(open) => {
          if (!open) setReverseTargetId(null)
        }}
        title="Reverse ledger entry"
        description="Creates an approval request to post an equal and opposite entry."
        requireReason
        onConfirm={(reason) => reverseMutation.mutate(reason)}
        isPending={reverseMutation.isPending}
      />
    </div>
  )
}
