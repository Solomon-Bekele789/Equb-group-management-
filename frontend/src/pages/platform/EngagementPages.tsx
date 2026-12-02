import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useSearchParams } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { DateDisplay } from '@/components/DateDisplay'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface NotificationItem {
  id: string
  category: string
  type: string
  template_key: string
  params: Record<string, unknown>
  read_at: string | null
  created_at: string
}

interface PrefItem {
  category: string
  push: boolean
  sms: boolean
  in_app: boolean
}

interface SearchHit {
  type: string
  id: string
  title: string
  subtitle: string | null
}

interface ClosureCheck {
  group_id: string
  status: string
  can_close: boolean
  can_close_with_notes: boolean
  ledger_balance: string
  outstanding_arrears_count: number
  outstanding_arrears_amount: string
  checks: Array<{
    key: string
    passed: boolean
    note_allowed: boolean
    detail: string
  }>
  failing_checks: string[]
}

export function NotificationsPage() {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const query = useInfiniteQuery({
    queryKey: ['notifications-list'],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: NotificationItem[]; next_cursor: string | null }>(
        '/api/v1/notifications',
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const prefsQuery = useQuery({
    queryKey: ['notification-preferences'],
    queryFn: () =>
      apiClient.get<{ preferences: PrefItem[] }>('/api/v1/me/notification-preferences'),
  })

  const markReadMutation = useMutation({
    mutationFn: (id: string) => apiClient.post(`/api/v1/notifications/${id}/read`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['notifications-list'] })
      void qc.invalidateQueries({ queryKey: ['unread-count'] })
    },
  })

  const markAllMutation = useMutation({
    mutationFn: () => apiClient.post('/api/v1/notifications/read-all', {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['notifications-list'] })
      void qc.invalidateQueries({ queryKey: ['unread-count'] })
      pushToast('All notifications marked read.', 'success')
    },
  })

  const togglePrefMutation = useMutation({
    mutationFn: (nextPrefs: PrefItem[]) =>
      apiClient.put('/api/v1/me/notification-preferences', { preferences: nextPrefs }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['notification-preferences'] })
      pushToast('Notification preferences saved.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const rows = query.data?.pages.flatMap((p) => p.items) ?? []
  const prefs = prefsQuery.data?.preferences ?? []

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.notifications')}</h1>
        <Button size="sm" variant="secondary" onClick={() => markAllMutation.mutate()}>
          {t('notifications.markAllRead')}
        </Button>
      </div>

      <Card title="Inbox">
        {query.isLoading ? (
          <LoadingState />
        ) : rows.length === 0 ? (
          <EmptyState title="You are all caught up." />
        ) : (
          <div className="space-y-2 text-sm">
            {rows.map((n) => (
              <div
                key={n.id}
                className="flex flex-wrap items-center justify-between gap-2 border-b pb-2 last:border-b-0"
              >
                <div>
                  <span className={n.read_at ? 'opacity-70' : 'font-semibold'}>
                    {n.type} ({n.category})
                  </span>
                  <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                    <DateDisplay iso={n.created_at} withTime />
                  </div>
                </div>
                {!n.read_at && (
                  <Button size="sm" variant="secondary" onClick={() => markReadMutation.mutate(n.id)}>
                    Mark read
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>

      {prefs.length > 0 && (
        <Card title={t('notifications.preferences')}>
          <div className="space-y-2 text-sm">
            {prefs.map((pref, idx) => (
              <div key={pref.category} className="flex flex-wrap items-center justify-between gap-4 border-b pb-2 last:border-b-0">
                <span className="font-medium">{pref.category}</span>
                <div className="flex gap-4">
                  {(['in_app', 'push', 'sms'] as const).map((chan) => (
                    <label key={chan} className="flex items-center gap-1.5 text-xs">
                      <input
                        type="checkbox"
                        checked={pref[chan]}
                        onChange={(e) => {
                          const updated = prefs.map((item, i) =>
                            i === idx ? { ...item, [chan]: e.target.checked } : item,
                          )
                          togglePrefMutation.mutate(updated)
                        }}
                      />
                      <span>{chan}</span>
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  )
}

export function SearchPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const [draftQ, setDraftQ] = useState(q)

  const query = useQuery({
    queryKey: ['group-search', activeGroupId, q],
    enabled: Boolean(activeGroupId) && q.trim().length >= 2,
    queryFn: () =>
      apiClient.get<{ query: string; results: Record<string, SearchHit[]> }>(
        `/api/v1/groups/${activeGroupId}/search`,
        { query: { q } },
      ),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.search')}</h1>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          setParams({ q: draftQ })
        }}
        className="flex gap-2"
      >
        <TextInput
          minLength={2}
          maxLength={64}
          placeholder="Search members, payments, announcements..."
          value={draftQ}
          onChange={(e) => setDraftQ(e.target.value)}
        />
        <Button type="submit">{t('nav.search')}</Button>
      </form>

      {query.isLoading ? (
        <LoadingState />
      ) : query.isError ? (
        <ErrorState onRetry={() => void query.refetch()} />
      ) : query.data ? (
        <div className="space-y-4">
          {Object.entries(query.data.results).map(([bucket, hits]) => (
            <Card key={bucket} title={`${bucket} (${hits.length})`}>
              {hits.length === 0 ? (
                <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                  No matches.
                </p>
              ) : (
                <ul className="space-y-1.5 text-sm">
                  {hits.map((h) => (
                    <li key={h.id} className="flex justify-between">
                      <span className="font-medium">{h.title}</span>
                      {h.subtitle && (
                        <span className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                          {h.subtitle}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          ))}
        </div>
      ) : null}
    </div>
  )
}

export function ClosurePage() {
  const { activeGroupId, refreshMe } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [ackNote, setAckNote] = useState('')
  const [resNote, setResNote] = useState('')

  const query = useQuery({
    queryKey: ['closure-check', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<ClosureCheck>(`/api/v1/groups/${activeGroupId}/closure-check`),
  })

  const closeMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/close`, {
        acknowledgment_note: ackNote || null,
        residual_balance_note: resNote || null,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['closure-check', activeGroupId] })
      pushToast('Group closure approval requested.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const archiveMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/groups/${activeGroupId}/archive`, {}),
    onSuccess: async () => {
      await refreshMe()
      void qc.invalidateQueries({ queryKey: ['closure-check', activeGroupId] })
      pushToast('Group archived (now read-only).', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />
  if (query.isLoading) return <LoadingState />
  if (query.isError || !query.data) return <ErrorState onRetry={() => void query.refetch()} />

  const c = query.data

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.closure')}</h1>
        <StatusBadge namespace="group_status" value={c.status} />
      </div>

      <Card title="Closure readiness checklist">
        <div className="space-y-2 text-sm">
          {c.checks.map((item) => (
            <div key={item.key} className="flex items-center justify-between border-b pb-1.5 last:border-b-0">
              <span>{item.detail}</span>
              <StatusBadge namespace="approval_status" value={item.passed ? 'approved' : 'rejected'} />
            </div>
          ))}
        </div>
        <p className="mt-3 text-xs" style={{ color: 'var(--color-text-muted)' }}>
          Ledger balance: <MoneyText value={c.ledger_balance} /> · Arrears:{' '}
          {c.outstanding_arrears_count} (<MoneyText value={c.outstanding_arrears_amount} />)
        </p>
      </Card>

      <RoleGuard roles={['owner']}>
        {c.status === 'active' && (
          <Card title="Close group">
            <div className="space-y-3">
              {c.outstanding_arrears_count > 0 && (
                <FormField label="Arrears acknowledgment note">
                  <TextInput value={ackNote} onChange={(e) => setAckNote(e.target.value)} />
                </FormField>
              )}
              {Number(c.ledger_balance) !== 0 && (
                <FormField label="Residual balance disposition note">
                  <TextInput value={resNote} onChange={(e) => setResNote(e.target.value)} />
                </FormField>
              )}
              <div className="flex gap-2">
                <Button
                  disabled={!c.can_close_with_notes || closeMutation.isPending}
                  onClick={() => closeMutation.mutate()}
                >
                  {t('closure.initiate')}
                </Button>
                <Link to="/reports">
                  <Button variant="secondary">{t('nav.reports')}</Button>
                </Link>
              </div>
            </div>
          </Card>
        )}

        {c.status === 'completed' && (
          <Card title="Archive">
            <Button
              variant="secondary"
              disabled={archiveMutation.isPending}
              onClick={() => archiveMutation.mutate()}
            >
              {t('closure.archive')}
            </Button>
          </Card>
        )}
      </RoleGuard>
    </div>
  )
}
