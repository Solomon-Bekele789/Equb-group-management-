import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { apiClient } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { DatePickerField } from '@/components/DatePickerField'
import { FileUploadField } from '@/components/FileUploadField'
import { MoneyInput } from '@/components/MoneyInput'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface ExpenseItem {
  id: string
  group_id: string
  title: string
  category: string | null
  amount: string
  incurred_on: string
  payee: string | null
  method: 'cash' | 'bank_transfer' | 'mobile_money'
  status: string
  approval_request_id: string | null
  created_at: string
}

interface ReconciliationItem {
  id: string
  group_id: string
  as_of: string
  ledger_balance: string
  counted_total: string
  difference: string
  status: string
  note: string | null
  lines: Array<{ method: string; ledger_amount: string; counted_amount: string }>
}

export function ExpensesPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [statusFilter, setStatusFilter] = useState('')
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('operations')
  const [amount, setAmount] = useState('250.00')
  const [incurredOn, setIncurredOn] = useState('2026-12-01')
  const [payee, setPayee] = useState('')
  const [method, setMethod] = useState<'cash' | 'bank_transfer' | 'mobile_money'>('cash')
  const [documentIds, setDocumentIds] = useState<string[]>([])

  const listQuery = useInfiniteQuery({
    queryKey: ['expenses', activeGroupId, statusFilter],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: ExpenseItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/expenses`,
        { query: { status: statusFilter || undefined, cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/expenses`, {
        title,
        category: category || null,
        amount,
        incurred_on: incurredOn,
        payee: payee || null,
        method,
        document_ids: documentIds,
      }),
    onSuccess: () => {
      setTitle('')
      setPayee('')
      setDocumentIds([])
      void qc.invalidateQueries({ queryKey: ['expenses', activeGroupId] })
      pushToast('Expense submitted for approval.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const cancelMutation = useMutation({
    mutationFn: (id: string) => apiClient.post(`/api/v1/expenses/${id}/cancel`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['expenses', activeGroupId] })
      pushToast('Expense cancelled.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const handleEvidence = async (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('kind', 'expense_evidence')
    try {
      const doc = await apiClient.upload<{ id: string }>(
        `/api/v1/groups/${activeGroupId}/documents`,
        fd,
      )
      setDocumentIds((prev) => [...prev, doc.id])
      pushToast('Evidence attached.', 'success')
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />
  const rows = listQuery.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.expenses')}</h1>
        <SelectInput
          aria-label="Filter expenses by status"
          className="w-44"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All statuses</option>
          <option value="pending">Pending</option>
          <option value="posted">Posted</option>
          <option value="rejected">Rejected</option>
          <option value="cancelled">Cancelled</option>
        </SelectInput>
      </div>

      <RoleGuard roles={['owner', 'treasurer']}>
        <Card title={t('expenses.create')}>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault()
              createMutation.mutate()
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <FormField label="Title">
              <TextInput value={title} onChange={(e) => setTitle(e.target.value)} required />
            </FormField>
            <FormField label="Category">
              <TextInput value={category} onChange={(e) => setCategory(e.target.value)} />
            </FormField>
            <FormField label="Amount">
              <MoneyInput value={amount} onChange={(e) => setAmount(e.target.value)} />
            </FormField>
            <FormField label="Incurred date">
              <DatePickerField value={incurredOn} onChange={setIncurredOn} />
            </FormField>
            <FormField label="Payee">
              <TextInput value={payee} onChange={(e) => setPayee(e.target.value)} />
            </FormField>
            <FormField label="Method">
              <SelectInput
                value={method}
                onChange={(e) =>
                  setMethod(e.target.value as 'cash' | 'bank_transfer' | 'mobile_money')
                }
              >
                <option value="cash">Cash</option>
                <option value="bank_transfer">Bank transfer</option>
                <option value="mobile_money">Mobile money</option>
              </SelectInput>
            </FormField>
            <div className="sm:col-span-2">
              <FileUploadField
                label="Receipt / evidence (optional)"
                onFileSelected={(f) => void handleEvidence(f)}
              />
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={createMutation.isPending}>
                {t('common.actions.submit')}
              </Button>
            </div>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={rows}
        rowKey={(e) => e.id}
        isLoading={listQuery.isLoading}
        hasMore={listQuery.hasNextPage}
        onLoadMore={() => void listQuery.fetchNextPage()}
        columns={[
          { key: 'title', header: 'Title', render: (e) => e.title },
          { key: 'method', header: 'Method', render: (e) => e.method },
          { key: 'date', header: 'Date', render: (e) => <DateDisplay iso={e.incurred_on} /> },
          { key: 'amount', header: 'Amount', align: 'right', render: (e) => <MoneyText value={e.amount} /> },
          {
            key: 'status',
            header: 'Status',
            render: (e) => <StatusBadge namespace="approval_status" value={e.status} />,
          },
          {
            key: 'actions',
            header: '',
            render: (e) =>
              e.status === 'pending' ? (
                <RoleGuard roles={['owner', 'treasurer']}>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => cancelMutation.mutate(e.id)}
                  >
                    {t('common.actions.cancel')}
                  </Button>
                </RoleGuard>
              ) : null,
          },
        ]}
      />
    </div>
  )
}

export function ReconciliationsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [cashCounted, setCashCounted] = useState('0.00')
  const [bankCounted, setBankCounted] = useState('0.00')
  const [mobileCounted, setMobileCounted] = useState('0.00')
  const [note, setNote] = useState('')
  const [resolveTarget, setResolveTarget] = useState<ReconciliationItem | null>(null)
  const [resolutionMode, setResolutionMode] = useState<'adjustment' | 'accept'>('adjustment')

  const listQuery = useInfiniteQuery({
    queryKey: ['reconciliations', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: ReconciliationItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/reconciliations`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/reconciliations`, {
        note: note || null,
        lines: [
          { method: 'cash', counted_amount: cashCounted },
          { method: 'bank_transfer', counted_amount: bankCounted },
          { method: 'mobile_money', counted_amount: mobileCounted },
        ],
      }),
    onSuccess: () => {
      setNote('')
      void qc.invalidateQueries({ queryKey: ['reconciliations', activeGroupId] })
      pushToast('Reconciliation recorded.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const resolveMutation = useMutation({
    mutationFn: (reason?: string) =>
      apiClient.post(`/api/v1/reconciliations/${resolveTarget?.id}/resolve`, {
        resolution: resolutionMode,
        method: resolutionMode === 'adjustment' ? 'cash' : undefined,
        note: reason ?? 'Resolved',
      }),
    onSuccess: () => {
      setResolveTarget(null)
      void qc.invalidateQueries({ queryKey: ['reconciliations', activeGroupId] })
      pushToast('Reconciliation resolution approval requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />
  const rows = listQuery.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.reconciliations')}</h1>

      <RoleGuard roles={['owner', 'treasurer']}>
        <Card title={t('reconciliation.create')}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              createMutation.mutate()
            }}
            className="grid gap-3 sm:grid-cols-4"
          >
            <FormField label="Cash counted">
              <MoneyInput value={cashCounted} onChange={(e) => setCashCounted(e.target.value)} />
            </FormField>
            <FormField label="Bank transfer counted">
              <MoneyInput value={bankCounted} onChange={(e) => setBankCounted(e.target.value)} />
            </FormField>
            <FormField label="Mobile money counted">
              <MoneyInput value={mobileCounted} onChange={(e) => setMobileCounted(e.target.value)} />
            </FormField>
            <FormField label="Note">
              <TextInput value={note} onChange={(e) => setNote(e.target.value)} />
            </FormField>
            <div className="sm:col-span-4">
              <Button type="submit" disabled={createMutation.isPending}>
                {t('common.actions.submit')}
              </Button>
            </div>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={rows}
        rowKey={(r) => r.id}
        isLoading={listQuery.isLoading}
        hasMore={listQuery.hasNextPage}
        onLoadMore={() => void listQuery.fetchNextPage()}
        columns={[
          { key: 'asOf', header: 'As of', render: (r) => <DateDisplay iso={r.as_of} /> },
          { key: 'ledger', header: 'Ledger', align: 'right', render: (r) => <MoneyText value={r.ledger_balance} /> },
          { key: 'counted', header: 'Counted', align: 'right', render: (r) => <MoneyText value={r.counted_total} /> },
          { key: 'diff', header: 'Diff', align: 'right', render: (r) => <MoneyText value={r.difference} /> },
          {
            key: 'status',
            header: 'Status',
            render: (r) => <StatusBadge namespace="approval_status" value={r.status} />,
          },
          {
            key: 'actions',
            header: '',
            render: (r) =>
              r.status === 'open' ? (
                <RoleGuard roles={['owner', 'treasurer']}>
                  <div className="flex gap-1.5">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setResolutionMode('adjustment')
                        setResolveTarget(r)
                      }}
                    >
                      Adjust
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setResolutionMode('accept')
                        setResolveTarget(r)
                      }}
                    >
                      Accept
                    </Button>
                  </div>
                </RoleGuard>
              ) : null,
          },
        ]}
      />

      <ConfirmDialog
        open={resolveTarget !== null}
        onOpenChange={(open) => {
          if (!open) setResolveTarget(null)
        }}
        title={`${t('reconciliation.resolve')} (${resolutionMode})`}
        description="Creates an approval request to resolve this cashbook variance."
        requireReason
        onConfirm={(reason) => resolveMutation.mutate(reason)}
        isPending={resolveMutation.isPending}
      />
    </div>
  )
}
