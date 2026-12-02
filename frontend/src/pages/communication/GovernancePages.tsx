import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface PollItem {
  id: string
  kind: 'poll' | 'proposal'
  title: string
  description: string | null
  status: string
  closes_at: string
  quorum_percent: number
  threshold_percent: number
  eligible_count: number
  result_reason: string | null
  options: Array<{ id: string; label: string; votes_count: number }>
  my_vote: { choice?: string | null; option_id?: string | null } | null
}

interface PollResult {
  poll_id: string
  status: string
  eligible_count: number
  total_cast: number
  quorum_met: boolean
  breakdown: Record<string, number>
}

interface RuleChangeItem {
  id: string
  poll_id: string | null
  changes: Record<string, unknown>
  status: string
  effective_from_round_no: number | null
  created_at: string
}

export function PollsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [kind, setKind] = useState<'poll' | 'proposal'>('poll')
  const [title, setTitle] = useState('')
  const [optionsText, setOptionsText] = useState('Saturday 10:00,Sunday 14:00')
  const [graceDaysChange, setGraceDaysChange] = useState(3)

  const query = useInfiniteQuery({
    queryKey: ['polls', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: PollItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/polls`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const createMutation = useMutation({
    mutationFn: () => {
      const closesAt = new Date(Date.now() + 72 * 3600 * 1000).toISOString()
      return apiClient.post(`/api/v1/groups/${activeGroupId}/polls`, {
        kind,
        title,
        closes_at: closesAt,
        options:
          kind === 'poll'
            ? optionsText
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean)
            : [],
        proposed_changes: kind === 'proposal' ? { grace_days: graceDaysChange } : null,
      })
    },
    onSuccess: () => {
      setTitle('')
      void qc.invalidateQueries({ queryKey: ['polls', activeGroupId] })
      pushToast('Poll opened.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />
  const rows = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.polls')}</h1>
        <Link to="/rule-changes">
          <Button size="sm" variant="secondary">
            {t('nav.ruleChanges')}
          </Button>
        </Link>
      </div>

      <RoleGuard roles={['owner', 'secretary', 'treasurer']}>
        <Card title={t('polls.create')}>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault()
              createMutation.mutate()
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <FormField label="Kind">
              <SelectInput
                value={kind}
                onChange={(e) => setKind(e.target.value as 'poll' | 'proposal')}
              >
                <option value="poll">Poll (multiple options)</option>
                <option value="proposal">Rule Proposal (Yes/No/Abstain)</option>
              </SelectInput>
            </FormField>
            <FormField label="Title">
              <TextInput minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} required />
            </FormField>
            {kind === 'poll' ? (
              <FormField label="Options (comma-separated, 2–10)">
                <TextInput value={optionsText} onChange={(e) => setOptionsText(e.target.value)} />
              </FormField>
            ) : (
              <FormField label="Proposed grace days">
                <TextInput
                  type="number"
                  min={0}
                  max={14}
                  value={graceDaysChange}
                  onChange={(e) => setGraceDaysChange(Number(e.target.value) || 0)}
                />
              </FormField>
            )}
            <div className="sm:col-span-2">
              <Button type="submit" disabled={createMutation.isPending}>
                {t('common.actions.create')}
              </Button>
            </div>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={rows}
        rowKey={(p) => p.id}
        isLoading={query.isLoading}
        hasMore={query.hasNextPage}
        onLoadMore={() => void query.fetchNextPage()}
        columns={[
          {
            key: 'title',
            header: 'Title',
            render: (p) => (
              <Link to={`/polls/${p.id}`} className="font-medium underline">
                {p.title}
              </Link>
            ),
          },
          { key: 'kind', header: 'Kind', render: (p) => p.kind },
          { key: 'closes', header: 'Closes', render: (p) => <DateDisplay iso={p.closes_at} withTime /> },
          {
            key: 'status',
            header: 'Status',
            render: (p) => <StatusBadge namespace="approval_status" value={p.status} />,
          },
        ]}
      />
    </div>
  )
}

export function PollDetailPage() {
  const { id } = useParams()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const pollQuery = useQuery({
    queryKey: ['poll', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<PollItem>(`/api/v1/polls/${id}`),
  })

  const resultQuery = useQuery({
    queryKey: ['poll-result', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<PollResult>(`/api/v1/polls/${id}/result`),
  })

  const voteMutation = useMutation({
    mutationFn: (payload: { choice?: 'yes' | 'no' | 'abstain'; option_id?: string }) =>
      apiClient.put(`/api/v1/polls/${id}/vote`, payload),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['poll', id] })
      void qc.invalidateQueries({ queryKey: ['poll-result', id] })
      pushToast('Vote recorded.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (pollQuery.isLoading) return <LoadingState />
  if (pollQuery.isError || !pollQuery.data) return <ErrorState onRetry={() => void pollQuery.refetch()} />

  const p = pollQuery.data

  return (
    <div className="space-y-6">
      <Card
        title={p.title}
        actions={<StatusBadge namespace="approval_status" value={p.status} />}
      >
        <p className="text-xs mb-3" style={{ color: 'var(--color-text-muted)' }}>
          Quorum: {p.quorum_percent}% · Threshold: &gt;{p.threshold_percent}% · Closes:{' '}
          <DateDisplay iso={p.closes_at} withTime />
        </p>

        {p.status === 'open' && (
          <div className="space-y-2">
            {p.kind === 'poll' ? (
              <div className="flex flex-wrap gap-2">
                {p.options.map((o) => (
                  <Button
                    key={o.id}
                    size="sm"
                    variant={p.my_vote?.option_id === o.id ? 'primary' : 'secondary'}
                    onClick={() => voteMutation.mutate({ option_id: o.id })}
                  >
                    {o.label} ({o.votes_count})
                  </Button>
                ))}
              </div>
            ) : (
              <div className="flex flex-wrap gap-2">
                {(['yes', 'no', 'abstain'] as const).map((choice) => (
                  <Button
                    key={choice}
                    size="sm"
                    variant={p.my_vote?.choice === choice ? 'primary' : 'secondary'}
                    onClick={() => voteMutation.mutate({ choice })}
                  >
                    {choice.toUpperCase()}
                  </Button>
                ))}
              </div>
            )}
          </div>
        )}
      </Card>

      {resultQuery.data && (
        <Card title="Vote summary">
          <p className="text-sm mb-2">
            Cast: {resultQuery.data.total_cast} / {resultQuery.data.eligible_count} · Quorum{' '}
            {resultQuery.data.quorum_met ? 'met' : 'not met'}
          </p>
          <div className="flex flex-wrap gap-3 text-xs">
            {Object.entries(resultQuery.data.breakdown).map(([k, v]) => (
              <span key={k} className="rounded border px-2 py-1">
                {k}: {v}
              </span>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}

export function RuleChangesPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()
  const [graceDays, setGraceDays] = useState(4)

  const query = useQuery({
    queryKey: ['rule-changes', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () => apiClient.get<RuleChangeItem[]>(`/api/v1/groups/${activeGroupId}/rule-changes`),
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/rule-changes`, {
        changes: { grace_days: graceDays },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['rule-changes', activeGroupId] })
      pushToast('Rule change proposed.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const applyMutation = useMutation({
    mutationFn: (id: string) => apiClient.post(`/api/v1/rule-changes/${id}/apply`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['rule-changes', activeGroupId] })
      pushToast('Rule change application requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.ruleChanges')}</h1>

      <RoleGuard roles={['owner']}>
        <Card title="Direct rule change (when voting not required)">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              createMutation.mutate()
            }}
            className="flex flex-wrap items-end gap-3"
          >
            <FormField label="New grace days">
              <TextInput
                type="number"
                min={0}
                max={14}
                value={graceDays}
                onChange={(e) => setGraceDays(Number(e.target.value) || 0)}
              />
            </FormField>
            <Button type="submit" disabled={createMutation.isPending}>
              {t('common.actions.submit')}
            </Button>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={query.data ?? []}
        rowKey={(r) => r.id}
        isLoading={query.isLoading}
        columns={[
          { key: 'changes', header: 'Changes', render: (r) => <code>{JSON.stringify(r.changes)}</code> },
          {
            key: 'status',
            header: 'Status',
            render: (r) => <StatusBadge namespace="approval_status" value={r.status} />,
          },
          {
            key: 'round',
            header: 'Effective Round',
            render: (r) => r.effective_from_round_no ?? 'Pending',
          },
          {
            key: 'actions',
            header: '',
            render: (r) =>
              r.status === 'pending_application' ? (
                <RoleGuard roles={['owner']}>
                  <Button size="sm" onClick={() => applyMutation.mutate(r.id)}>
                    {t('ruleChanges.apply')}
                  </Button>
                </RoleGuard>
              ) : null,
          },
        ]}
      />
    </div>
  )
}
