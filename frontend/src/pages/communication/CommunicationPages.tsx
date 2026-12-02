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

interface AnnouncementItem {
  id: string
  title: string
  body: string
  pinned: boolean
  published_at: string
}

interface CommentItem {
  id: string
  author_id: string
  body: string
  hidden_at: string | null
  created_at: string
}

interface MeetingItem {
  id: string
  title: string
  agenda: string | null
  scheduled_at: string
  duration_min: number | null
  location: string | null
  online_url: string | null
  status: string
  minutes: string | null
  version: number
}

interface DecisionItem {
  id: string
  text: string
  poll_id: string | null
  created_at: string
}

function AnnouncementThread({ announcementId }: { announcementId: string }) {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()
  const [body, setBody] = useState('')

  const commentsQuery = useQuery({
    queryKey: ['ann-comments', announcementId],
    queryFn: () => apiClient.get<CommentItem[]>(`/api/v1/announcements/${announcementId}/comments`),
  })

  const addMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/announcements/${announcementId}/comments`, { body }),
    onSuccess: () => {
      setBody('')
      void qc.invalidateQueries({ queryKey: ['ann-comments', announcementId] })
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const hideMutation = useMutation({
    mutationFn: (commentId: string) =>
      apiClient.post(`/api/v1/announcement-comments/${commentId}/hide`, {}),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['ann-comments', announcementId] }),
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  return (
    <div className="mt-3 border-t pt-3 space-y-2 text-xs">
      {(commentsQuery.data ?? []).map((c) => (
        <div key={c.id} className="flex items-center justify-between gap-2">
          <span className={c.hidden_at ? 'line-through opacity-50' : ''}>{c.body}</span>
          {!c.hidden_at && (
            <RoleGuard roles={['owner', 'secretary']}>
              <Button size="sm" variant="ghost" onClick={() => hideMutation.mutate(c.id)}>
                Hide
              </Button>
            </RoleGuard>
          )}
        </div>
      ))}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (body.trim()) addMutation.mutate()
        }}
        className="flex gap-2 pt-1"
      >
        <TextInput
          placeholder="Reply..."
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />
        <Button size="sm" type="submit" disabled={addMutation.isPending}>
          Send
        </Button>
      </form>
    </div>
  )
}

export function AnnouncementsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [pinned, setPinned] = useState(false)

  const query = useInfiniteQuery({
    queryKey: ['announcements', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: AnnouncementItem[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/announcements`,
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/announcements`, {
        title,
        body,
        pinned,
        notify: true,
      }),
    onSuccess: () => {
      setTitle('')
      setBody('')
      setPinned(false)
      void qc.invalidateQueries({ queryKey: ['announcements', activeGroupId] })
      pushToast('Announcement posted.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => apiClient.delete(`/api/v1/announcements/${id}`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['announcements', activeGroupId] }),
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />
  const items = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.announcements')}</h1>

      <RoleGuard roles={['owner', 'secretary']}>
        <Card title={t('announcements.create')}>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault()
              createMutation.mutate()
            }}
            className="space-y-3"
          >
            <FormField label="Title">
              <TextInput minLength={3} maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} required />
            </FormField>
            <FormField label="Message">
              <TextInput value={body} onChange={(e) => setBody(e.target.value)} required />
            </FormField>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={pinned} onChange={(e) => setPinned(e.target.checked)} />
              <span>Pin to top</span>
            </label>
            <Button type="submit" disabled={createMutation.isPending}>
              {t('common.actions.submit')}
            </Button>
          </form>
        </Card>
      </RoleGuard>

      {query.isLoading ? (
        <LoadingState />
      ) : items.length === 0 ? (
        <EmptyState title="No announcements yet." />
      ) : (
        <div className="space-y-4">
          {items.map((a) => (
            <Card
              key={a.id}
              title={a.pinned ? `[Pinned] ${a.title}` : a.title}
              actions={
                <RoleGuard roles={['owner', 'secretary']}>
                  <Button size="sm" variant="danger" onClick={() => deleteMutation.mutate(a.id)}>
                    {t('common.actions.delete')}
                  </Button>
                </RoleGuard>
              }
            >
              <p className="text-sm">{a.body}</p>
              <p className="mt-1 text-xs" style={{ color: 'var(--color-text-muted)' }}>
                <DateDisplay iso={a.published_at} withTime />
              </p>
              <AnnouncementThread announcementId={a.id} />
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

export function MeetingsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [title, setTitle] = useState('')
  const [agenda, setAgenda] = useState('')
  const [scheduledAt, setScheduledAt] = useState('2026-12-20T15:00')
  const [location, setLocation] = useState('')

  const query = useQuery({
    queryKey: ['meetings', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () => apiClient.get<MeetingItem[]>(`/api/v1/groups/${activeGroupId}/meetings`),
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/meetings`, {
        title,
        agenda: agenda || null,
        scheduled_at: new Date(scheduledAt).toISOString(),
        location: location || null,
      }),
    onSuccess: () => {
      setTitle('')
      setAgenda('')
      setLocation('')
      void qc.invalidateQueries({ queryKey: ['meetings', activeGroupId] })
      pushToast('Meeting scheduled.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold">{t('nav.meetings')}</h1>

      <RoleGuard roles={['owner', 'secretary']}>
        <Card title={t('meetings.create')}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              createMutation.mutate()
            }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <FormField label="Title">
              <TextInput minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} required />
            </FormField>
            <FormField label="Scheduled date & time">
              <TextInput
                type="datetime-local"
                value={scheduledAt}
                onChange={(e) => setScheduledAt(e.target.value)}
                required
              />
            </FormField>
            <FormField label="Location / meeting link">
              <TextInput value={location} onChange={(e) => setLocation(e.target.value)} />
            </FormField>
            <FormField label="Agenda">
              <TextInput value={agenda} onChange={(e) => setAgenda(e.target.value)} />
            </FormField>
            <div className="sm:col-span-2">
              <Button type="submit" disabled={createMutation.isPending}>
                {t('common.actions.create')}
              </Button>
            </div>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={query.data ?? []}
        rowKey={(m) => m.id}
        isLoading={query.isLoading}
        columns={[
          {
            key: 'title',
            header: 'Title',
            render: (m) => (
              <Link to={`/meetings/${m.id}`} className="font-medium underline">
                {m.title}
              </Link>
            ),
          },
          { key: 'when', header: 'Scheduled', render: (m) => <DateDisplay iso={m.scheduled_at} withTime /> },
          {
            key: 'status',
            header: 'Status',
            render: (m) => <StatusBadge namespace="round_status" value={m.status} />,
          },
        ]}
      />
    </div>
  )
}

export function MeetingDetailPage() {
  const { id } = useParams()
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [minutesDraft, setMinutesDraft] = useState('')
  const [decisionText, setDecisionText] = useState('')
  const [attendanceStatus, setAttendanceStatus] = useState<'present' | 'absent' | 'excused'>('present')
  const [selectedMemId, setSelectedMemId] = useState('')

  const mtgQuery = useQuery({
    queryKey: ['meeting', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<MeetingItem>(`/api/v1/meetings/${id}`),
  })

  const decisionsQuery = useQuery({
    queryKey: ['meeting-decisions', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<DecisionItem[]>(`/api/v1/meetings/${id}/decisions`),
  })

  const membersQuery = useQuery({
    queryKey: ['mtg-members', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<{ items: Array<{ id: string; member_no: number; display_name: string }> }>(
        `/api/v1/groups/${activeGroupId}/members`,
        { query: { limit: 100 } },
      ),
  })

  const rsvpMutation = useMutation({
    mutationFn: (rsvp: 'going' | 'maybe' | 'declined') =>
      apiClient.put(`/api/v1/meetings/${id}/rsvp`, { rsvp }),
    onSuccess: () => pushToast('RSVP recorded.', 'success'),
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const minutesMutation = useMutation({
    mutationFn: () =>
      apiClient.put(`/api/v1/meetings/${id}/minutes`, {
        minutes: minutesDraft,
        version: mtgQuery.data?.version ?? 1,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['meeting', id] })
      pushToast('Minutes saved.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const decisionMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/meetings/${id}/decisions`, { text: decisionText }),
    onSuccess: () => {
      setDecisionText('')
      void qc.invalidateQueries({ queryKey: ['meeting-decisions', id] })
      pushToast('Decision logged.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const attendanceMutation = useMutation({
    mutationFn: () =>
      apiClient.put(`/api/v1/meetings/${id}/attendance`, {
        entries: [
          {
            membership_id: selectedMemId || membersQuery.data?.items[0]?.id,
            status: attendanceStatus,
          },
        ],
      }),
    onSuccess: () => pushToast('Attendance updated.', 'success'),
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (mtgQuery.isLoading) return <LoadingState />
  if (mtgQuery.isError || !mtgQuery.data) return <ErrorState onRetry={() => void mtgQuery.refetch()} />

  const m = mtgQuery.data

  return (
    <div className="space-y-6">
      <Card
        title={m.title}
        actions={<StatusBadge namespace="round_status" value={m.status} />}
      >
        <p className="text-sm mb-3">
          When: <DateDisplay iso={m.scheduled_at} withTime />{' '}
          {m.location && `— ${m.location}`}
        </p>
        {m.agenda && <p className="text-sm mb-3">{m.agenda}</p>}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => rsvpMutation.mutate('going')}>
            Going
          </Button>
          <Button size="sm" variant="secondary" onClick={() => rsvpMutation.mutate('maybe')}>
            Maybe
          </Button>
          <Button size="sm" variant="secondary" onClick={() => rsvpMutation.mutate('declined')}>
            Decline
          </Button>
        </div>
      </Card>

      <RoleGuard roles={['owner', 'secretary']}>
        <Card title="Record attendance (after start)">
          <div className="flex flex-wrap gap-2 items-end">
            <SelectInput
              className="w-56"
              value={selectedMemId || membersQuery.data?.items[0]?.id || ''}
              onChange={(e) => setSelectedMemId(e.target.value)}
            >
              {(membersQuery.data?.items ?? []).map((mem) => (
                <option key={mem.id} value={mem.id}>
                  #{mem.member_no} — {mem.display_name}
                </option>
              ))}
            </SelectInput>
            <SelectInput
              className="w-36"
              value={attendanceStatus}
              onChange={(e) =>
                setAttendanceStatus(e.target.value as 'present' | 'absent' | 'excused')
              }
            >
              <option value="present">Present</option>
              <option value="absent">Absent</option>
              <option value="excused">Excused</option>
            </SelectInput>
            <Button size="sm" onClick={() => attendanceMutation.mutate()}>
              Save attendance
            </Button>
          </div>
        </Card>

        <Card title={`Minutes (v${m.version})`}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              minutesMutation.mutate()
            }}
            className="space-y-3"
          >
            <textarea
              className="w-full rounded-[var(--radius-control)] border p-2.5 text-sm"
              rows={4}
              defaultValue={m.minutes ?? ''}
              onChange={(e) => setMinutesDraft(e.target.value)}
              placeholder="Write meeting minutes..."
            />
            <Button type="submit" disabled={minutesMutation.isPending}>
              {t('meetings.saveMinutes')}
            </Button>
          </form>
        </Card>
      </RoleGuard>

      <Card title="Meeting decisions">
        <div className="space-y-2 text-sm mb-3">
          {(decisionsQuery.data ?? []).map((dec) => (
            <div key={dec.id} className="border-b pb-1.5 last:border-b-0">
              {dec.text}
            </div>
          ))}
        </div>
        <RoleGuard roles={['owner', 'secretary']}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (decisionText.trim()) decisionMutation.mutate()
            }}
            className="flex gap-2"
          >
            <TextInput
              placeholder="Record meeting decision..."
              value={decisionText}
              onChange={(e) => setDecisionText(e.target.value)}
            />
            <Button type="submit" size="sm">
              Add
            </Button>
          </form>
        </RoleGuard>
      </Card>
    </div>
  )
}
