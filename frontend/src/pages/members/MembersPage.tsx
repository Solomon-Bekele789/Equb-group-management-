import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable } from '@/components/DataTable'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { RoleGuard } from '@/components/RoleGuard'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface MemberItem {
  id: string
  group_id: string
  user_id: string | null
  member_no: number
  display_name: string
  phone: string | null
  role: string
  status: string
  payout_position: number | null
}

interface InvitationItem {
  id: string
  code: string
  role_on_join: string
  max_uses: number | null
  use_count: number
  revoked_at: string | null
}

interface JoinReqItem {
  id: string
  user_id: string
  status: string
  message: string | null
  created_at: string
}

export function MembersPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const qc = useQueryClient()

  const [displayName, setDisplayName] = useState('')
  const [phone, setPhone] = useState('')
  const [role, setRole] = useState('member')

  const membersQuery = useQuery({
    queryKey: ['members', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<MemberItem[]>(`/api/v1/groups/${activeGroupId}/members`),
  })

  const registerMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/members`, {
        display_name: displayName,
        phone: phone || null,
        role,
      }),
    onSuccess: () => {
      setDisplayName('')
      setPhone('')
      void qc.invalidateQueries({ queryKey: ['members', activeGroupId] })
      pushToast('Member registered.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.members')}</h1>
        <RoleGuard roles={['owner', 'treasurer', 'secretary']}>
          <div className="flex gap-2">
            <Link to="/invitations">
              <Button variant="secondary" size="sm">
                {t('nav.invitations')}
              </Button>
            </Link>
            <Link to="/join-requests">
              <Button variant="secondary" size="sm">
                {t('nav.joinRequests')}
              </Button>
            </Link>
          </div>
        </RoleGuard>
      </div>

      <RoleGuard roles={['owner', 'treasurer', 'secretary']}>
        <Card title={t('members.register')}>
          <form
            onSubmit={(e: FormEvent) => {
              e.preventDefault()
              registerMutation.mutate()
            }}
            className="grid gap-3 sm:grid-cols-4"
          >
            <TextInput
              placeholder="Full name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              required
            />
            <TextInput
              placeholder="+251911223344"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
            <SelectInput value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="member">Member</option>
              <option value="treasurer">Treasurer</option>
              <option value="secretary">Secretary</option>
              <option value="auditor">Auditor</option>
            </SelectInput>
            <Button type="submit" disabled={registerMutation.isPending}>
              {t('common.actions.create')}
            </Button>
          </form>
        </Card>
      </RoleGuard>

      <DataTable
        rows={membersQuery.data ?? []}
        rowKey={(m) => m.id}
        isLoading={membersQuery.isLoading}
        error={membersQuery.isError ? extractApiErrorMessage(membersQuery.error, t) : null}
        onRetry={() => void membersQuery.refetch()}
        onRowClick={(m) => navigate(`/members/${m.id}`)}
        columns={[
          { key: 'no', header: '#', render: (m) => `#${m.member_no}` },
          { key: 'name', header: 'Name', render: (m) => m.display_name },
          { key: 'role', header: 'Role', render: (m) => <span className="capitalize">{m.role}</span> },
          {
            key: 'status',
            header: 'Status',
            render: (m) => <StatusBadge namespace="membership_status" value={m.status} />,
          },
          {
            key: 'pos',
            header: 'Order',
            render: (m) => m.payout_position ?? '—',
          },
        ]}
      />
    </div>
  )
}

export function MemberDetailPage() {
  const { id } = useParams()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()
  const [removeOpen, setRemoveOpen] = useState(false)

  const memberQuery = useQuery({
    queryKey: ['member', id],
    enabled: Boolean(id),
    queryFn: () => apiClient.get<MemberItem>(`/api/v1/members/${id}`),
  })

  const summaryQuery = useQuery({
    queryKey: ['member-summary', id],
    enabled: Boolean(id),
    queryFn: () =>
      apiClient.get<{
        total_contributions: string
        total_penalties: string
        outstanding_balance: string
        missed_payments_count: number
      }>(`/api/v1/members/${id}/financial-summary`),
  })

  const actionMutation = useMutation({
    mutationFn: (action: 'suspend' | 'reinstate') =>
      apiClient.post(`/api/v1/members/${id}/${action}`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['member', id] })
      pushToast('Member status updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const removeMutation = useMutation({
    mutationFn: (reason?: string) =>
      apiClient.post(`/api/v1/members/${id}/remove`, {
        reason,
        settle_arrears: 'acknowledge',
      }),
    onSuccess: () => {
      setRemoveOpen(false)
      void qc.invalidateQueries({ queryKey: ['member', id] })
      pushToast('Member removed.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (memberQuery.isLoading) return <LoadingState />
  if (memberQuery.isError || !memberQuery.data) {
    return <ErrorState onRetry={() => void memberQuery.refetch()} />
  }

  const m = memberQuery.data

  return (
    <div className="space-y-6">
      <Card
        title={`${m.display_name} (#${m.member_no})`}
        actions={<StatusBadge namespace="membership_status" value={m.status} />}
      >
        <p className="text-sm" style={{ color: 'var(--color-text-muted)' }}>
          Role: <strong className="capitalize">{m.role}</strong> • Phone: {m.phone ?? 'Hidden / Unset'}
        </p>

        {summaryQuery.data && (
          <dl className="mt-4 grid gap-4 sm:grid-cols-4">
            <div>
              <dt className="text-xs" style={{ color: 'var(--color-text-muted)' }}>Contributed</dt>
              <dd><MoneyText value={summaryQuery.data.total_contributions} /></dd>
            </div>
            <div>
              <dt className="text-xs" style={{ color: 'var(--color-text-muted)' }}>Penalties</dt>
              <dd><MoneyText value={summaryQuery.data.total_penalties} /></dd>
            </div>
            <div>
              <dt className="text-xs" style={{ color: 'var(--color-text-muted)' }}>Outstanding</dt>
              <dd><MoneyText value={summaryQuery.data.outstanding_balance} /></dd>
            </div>
            <div>
              <dt className="text-xs" style={{ color: 'var(--color-text-muted)' }}>Missed</dt>
              <dd className="tabular-nums font-medium">{summaryQuery.data.missed_payments_count}</dd>
            </div>
          </dl>
        )}

        <RoleGuard roles={['owner']}>
          <div className="mt-6 flex flex-wrap gap-2">
            {m.status === 'active' && (
              <Button variant="secondary" size="sm" onClick={() => actionMutation.mutate('suspend')}>
                {t('members.suspend')}
              </Button>
            )}
            {m.status === 'suspended' && (
              <Button variant="secondary" size="sm" onClick={() => actionMutation.mutate('reinstate')}>
                {t('members.reinstate')}
              </Button>
            )}
            {m.status !== 'removed' && m.status !== 'left' && (
              <Button variant="danger" size="sm" onClick={() => setRemoveOpen(true)}>
                {t('members.remove')}
              </Button>
            )}
          </div>
        </RoleGuard>
      </Card>

      <ConfirmDialog
        open={removeOpen}
        onOpenChange={setRemoveOpen}
        title={t('members.remove')}
        description="Remove this member from future rounds? Any open arrears will be acknowledged."
        danger
        requireReason
        onConfirm={(reason) => removeMutation.mutateAsync(reason)}
        isPending={removeMutation.isPending}
      />
    </div>
  )
}

export function InvitationsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const query = useQuery({
    queryKey: ['invitations', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<InvitationItem[]>(`/api/v1/groups/${activeGroupId}/invitations`),
  })

  const createMutation = useMutation({
    mutationFn: () =>
      apiClient.post(`/api/v1/groups/${activeGroupId}/invitations`, {
        role_on_join: 'member',
        expires_in_days: 7,
        max_uses: 10,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['invitations', activeGroupId] })
      pushToast('Invitation created.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <Card
      title={t('nav.invitations')}
      actions={<Button size="sm" onClick={() => createMutation.mutate()}>Create invitation</Button>}
    >
      <DataTable
        rows={query.data ?? []}
        rowKey={(i) => i.id}
        isLoading={query.isLoading}
        columns={[
          { key: 'code', header: 'Code', render: (i) => <code>{i.code}</code> },
          { key: 'role', header: 'Role', render: (i) => i.role_on_join },
          { key: 'uses', header: 'Uses', render: (i) => `${i.use_count}/${i.max_uses ?? '∞'}` },
        ]}
      />
    </Card>
  )
}

export function JoinRequestsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const query = useQuery({
    queryKey: ['join-requests', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<JoinReqItem[]>(`/api/v1/groups/${activeGroupId}/join-requests`),
  })

  const decideMutation = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: 'approve' | 'reject' }) =>
      apiClient.post(`/api/v1/join-requests/${id}/${decision}`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['join-requests', activeGroupId] })
      pushToast('Request updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <Card title={t('nav.joinRequests')}>
      <DataTable
        rows={query.data ?? []}
        rowKey={(r) => r.id}
        isLoading={query.isLoading}
        columns={[
          { key: 'user', header: 'User', render: (r) => r.user_id.slice(0, 8) },
          { key: 'status', header: 'Status', render: (r) => r.status },
          {
            key: 'actions',
            header: 'Actions',
            render: (r) =>
              r.status === 'pending' ? (
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    onClick={() => decideMutation.mutate({ id: r.id, decision: 'approve' })}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => decideMutation.mutate({ id: r.id, decision: 'reject' })}
                  >
                    Reject
                  </Button>
                </div>
              ) : null,
          },
        ]}
      />
    </Card>
  )
}

export function JoinByCodePage() {
  const { code } = useParams()
  const { t } = useTranslation()
  const { refreshMe, setActiveGroupId } = useAuth()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const [displayName, setDisplayName] = useState('')

  const previewQuery = useQuery({
    queryKey: ['invite-preview', code],
    enabled: Boolean(code),
    queryFn: () =>
      apiClient.get<{
        group_id: string
        group_name: string
        member_count: number
        role_on_join: string
      }>(`/api/v1/invitations/${code}/preview`),
  })

  const joinMutation = useMutation({
    mutationFn: () =>
      apiClient.post<{ group_id: string }>(`/api/v1/invitations/${code}/join`, {
        display_name: displayName,
      }),
    onSuccess: async (res) => {
      await refreshMe()
      setActiveGroupId(res.group_id)
      pushToast('Joined Equb group!', 'success')
      navigate('/dashboard')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (previewQuery.isLoading) return <LoadingState />
  if (previewQuery.isError || !previewQuery.data) {
    return <ErrorState onRetry={() => void previewQuery.refetch()} />
  }

  return (
    <Card title={`Join ${previewQuery.data.group_name}`}>
      <p className="mb-4 text-sm" style={{ color: 'var(--color-text-muted)' }}>
        Members: {previewQuery.data.member_count} • Role: {previewQuery.data.role_on_join}
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          joinMutation.mutate()
        }}
        className="max-w-sm space-y-4"
      >
        <FormField label={t('auth.register.displayName')}>
          <TextInput
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            required
          />
        </FormField>
        <Button type="submit" disabled={joinMutation.isPending}>
          Join group
        </Button>
      </form>
    </Card>
  )
}
