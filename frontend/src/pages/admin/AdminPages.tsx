import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { apiClient } from '@/api/client'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { ErrorState, LoadingState } from '@/components/PageState'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface AdminStats {
  total_users: number
  active_users: number
  disabled_users: number
  total_groups: number
  active_groups: number
  suspended_groups: number
  completed_groups: number
  archived_groups: number
  total_memberships: number
}

interface AdminUserItem {
  id: string
  display_name: string
  language: string
  is_platform_admin: boolean
  status: 'active' | 'disabled'
  created_at: string
}

interface AdminGroupItem {
  id: string
  group_no: string
  name: string
  status: string
  member_count: number
  created_at: string
}

interface FeatureFlagItem {
  key: string
  enabled: boolean
}

export function AdminConsolePage() {
  const { user } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const [tab, setTab] = useState<'stats' | 'users' | 'groups' | 'flags' | 'config'>('stats')
  const [suspendGroupId, setSuspendGroupId] = useState<string | null>(null)
  const [minVersion, setMinVersion] = useState('1.0.0')

  const statsQuery = useQuery({
    queryKey: ['admin-stats'],
    enabled: Boolean(user?.is_platform_admin) && tab === 'stats',
    queryFn: () => apiClient.get<AdminStats>('/api/v1/admin/stats'),
  })

  const usersQuery = useInfiniteQuery({
    queryKey: ['admin-users'],
    enabled: Boolean(user?.is_platform_admin) && tab === 'users',
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: AdminUserItem[]; next_cursor: string | null }>(
        '/api/v1/admin/users',
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const groupsQuery = useInfiniteQuery({
    queryKey: ['admin-groups'],
    enabled: Boolean(user?.is_platform_admin) && tab === 'groups',
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: AdminGroupItem[]; next_cursor: string | null }>(
        '/api/v1/admin/groups',
        { query: { cursor: pageParam, limit: 25 } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const flagsQuery = useQuery({
    queryKey: ['admin-flags'],
    enabled: Boolean(user?.is_platform_admin) && tab === 'flags',
    queryFn: () => apiClient.get<FeatureFlagItem[]>('/api/v1/admin/feature-flags'),
  })

  const configQuery = useQuery({
    queryKey: ['admin-config'],
    enabled: Boolean(user?.is_platform_admin) && tab === 'config',
    queryFn: () =>
      apiClient.get<Array<{ key: string; value: Record<string, unknown> }>>(
        '/api/v1/admin/app-config',
      ),
  })

  const toggleUserMutation = useMutation({
    mutationFn: ({ id, enable }: { id: string; enable: boolean }) =>
      apiClient.post(`/api/v1/admin/users/${id}/${enable ? 'enable' : 'disable'}`, {}),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['admin-users'] })
      pushToast('User status updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const suspendGroupMutation = useMutation({
    mutationFn: (reason?: string) =>
      apiClient.post(`/api/v1/admin/groups/${suspendGroupId}/suspend`, {
        reason: reason ?? 'Admin review',
      }),
    onSuccess: () => {
      setSuspendGroupId(null)
      void qc.invalidateQueries({ queryKey: ['admin-groups'] })
      pushToast('Group suspended.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const toggleFlagMutation = useMutation({
    mutationFn: ({ key, enabled }: FeatureFlagItem) =>
      apiClient.patch(`/api/v1/admin/feature-flags/${key}`, { enabled }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin-flags'] }),
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const saveConfigMutation = useMutation({
    mutationFn: () =>
      apiClient.patch('/api/v1/admin/app-config/min_mobile_version', {
        value: { value: minVersion },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['admin-config'] })
      pushToast('App config updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!user?.is_platform_admin) {
    return (
      <Card title={t('admin.title')}>
        <p className="text-sm text-red-600">Platform administrator access (AAL2 MFA) required.</p>
      </Card>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('admin.title')}</h1>
        <div className="flex flex-wrap gap-1.5">
          {(['stats', 'users', 'groups', 'flags', 'config'] as const).map((k) => (
            <Button
              key={k}
              size="sm"
              variant={tab === k ? 'primary' : 'secondary'}
              onClick={() => setTab(k)}
            >
              {k}
            </Button>
          ))}
        </div>
      </div>

      {tab === 'stats' &&
        (statsQuery.isLoading ? (
          <LoadingState />
        ) : statsQuery.isError || !statsQuery.data ? (
          <ErrorState
            message={extractApiErrorMessage(statsQuery.error, t)}
            onRetry={() => void statsQuery.refetch()}
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-3">
            <Card title="Users">
              <div className="text-lg font-bold">
                {statsQuery.data.active_users} active / {statsQuery.data.total_users}
              </div>
            </Card>
            <Card title="Groups">
              <div className="text-lg font-bold">
                {statsQuery.data.active_groups} active / {statsQuery.data.total_groups}
              </div>
            </Card>
            <Card title="Memberships">
              <div className="text-lg font-bold">{statsQuery.data.total_memberships}</div>
            </Card>
          </div>
        ))}

      {tab === 'users' && (
        <DataTable
          rows={usersQuery.data?.pages.flatMap((p) => p.items) ?? []}
          rowKey={(u) => u.id}
          isLoading={usersQuery.isLoading}
          error={usersQuery.isError ? extractApiErrorMessage(usersQuery.error, t) : null}
          hasMore={usersQuery.hasNextPage}
          onLoadMore={() => void usersQuery.fetchNextPage()}
          columns={[
            { key: 'name', header: 'Name', render: (u) => u.display_name },
            { key: 'lang', header: 'Lang', render: (u) => u.language },
            {
              key: 'status',
              header: 'Status',
              render: (u) => <StatusBadge namespace="membership_status" value={u.status} />,
            },
            {
              key: 'actions',
              header: '',
              render: (u) =>
                u.status === 'active' ? (
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => toggleUserMutation.mutate({ id: u.id, enable: false })}
                  >
                    Disable
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => toggleUserMutation.mutate({ id: u.id, enable: true })}
                  >
                    Enable
                  </Button>
                ),
            },
          ]}
        />
      )}

      {tab === 'groups' && (
        <>
          <DataTable
            rows={groupsQuery.data?.pages.flatMap((p) => p.items) ?? []}
            rowKey={(g) => g.id}
            isLoading={groupsQuery.isLoading}
            error={groupsQuery.isError ? extractApiErrorMessage(groupsQuery.error, t) : null}
            hasMore={groupsQuery.hasNextPage}
            onLoadMore={() => void groupsQuery.fetchNextPage()}
            columns={[
              { key: 'name', header: 'Group', render: (g) => `${g.name} (${g.group_no})` },
              { key: 'cnt', header: 'Members', render: (g) => g.member_count },
              {
                key: 'status',
                header: 'Status',
                render: (g) => <StatusBadge namespace="group_status" value={g.status} />,
              },
              { key: 'created', header: 'Created', render: (g) => <DateDisplay iso={g.created_at} /> },
              {
                key: 'actions',
                header: '',
                render: (g) =>
                  g.status === 'active' ? (
                    <Button size="sm" variant="danger" onClick={() => setSuspendGroupId(g.id)}>
                      Suspend
                    </Button>
                  ) : null,
              },
            ]}
          />
          <ConfirmDialog
            open={suspendGroupId !== null}
            onOpenChange={(open) => {
              if (!open) setSuspendGroupId(null)
            }}
            title="Suspend group"
            description="Temporarily suspends all financial mutations in this group."
            requireReason
            danger
            onConfirm={(r) => suspendGroupMutation.mutate(r)}
            isPending={suspendGroupMutation.isPending}
          />
        </>
      )}

      {tab === 'flags' && (
        <Card title="Feature flags">
          <div className="space-y-2 text-sm">
            {(flagsQuery.data ?? []).map((f) => (
              <div key={f.key} className="flex items-center justify-between border-b pb-2 last:border-b-0">
                <code>{f.key}</code>
                <Button
                  size="sm"
                  variant={f.enabled ? 'primary' : 'secondary'}
                  onClick={() => toggleFlagMutation.mutate({ key: f.key, enabled: !f.enabled })}
                >
                  {f.enabled ? 'Enabled' : 'Disabled'}
                </Button>
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === 'config' && (
        <Card title="App config">
          <div className="space-y-3 text-sm">
            {(configQuery.data ?? []).map((cfg) => (
              <div key={cfg.key} className="flex justify-between border-b pb-1.5">
                <code>{cfg.key}</code>
                <code>{JSON.stringify(cfg.value)}</code>
              </div>
            ))}
            <div className="flex items-end gap-2 pt-2">
              <FormField label="Minimum mobile version">
                <TextInput value={minVersion} onChange={(e) => setMinVersion(e.target.value)} />
              </FormField>
              <Button size="sm" onClick={() => saveConfigMutation.mutate()}>
                Update
              </Button>
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
