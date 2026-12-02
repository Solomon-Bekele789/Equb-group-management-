import { zodResolver } from '@hookform/resolvers/zod'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { z } from 'zod'

import { apiClient } from '@/api/client'
import { DataTable } from '@/components/DataTable'
import { DateDisplay } from '@/components/DateDisplay'
import { DatePickerField } from '@/components/DatePickerField'
import { MoneyInput } from '@/components/MoneyInput'
import { MoneyText } from '@/components/MoneyText'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { StatusBadge } from '@/components/StatusBadge'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'
import { isValidMoneyString } from '@/lib/money'

const createGroupSchema = z.object({
  name: z.string().min(3).max(80),
  description: z.string().max(500).optional(),
  currency: z.string().length(3),
  timezone: z.string().min(3),
  contribution_amount: z.string().refine(isValidMoneyString, 'Invalid amount'),
  frequency: z.enum(['weekly', 'biweekly', 'monthly', 'custom_days']),
  interval_days: z.number().int().min(1).max(365).nullable().optional(),
  schedule_calendar: z.enum(['gregorian', 'ethiopian']),
  rounds_total: z.number().int().min(2).max(500),
  start_date: z.string().min(10),
  due_offset_days: z.number().int().min(0).max(30),
  grace_days: z.number().int().min(0).max(14),
  payout_method: z.enum(['fixed_rotation', 'random_draw']),
})

type CreateGroupForm = z.infer<typeof createGroupSchema>

interface GroupSettingsDetail {
  group_id: string
  penalty_enabled: boolean
  penalty_type: 'fixed' | 'percentage' | null
  penalty_value: string | null
  penalty_cap: string | null
  penalty_recurring: boolean
  allow_partial_payments: boolean
  payout_requires_full_collection: boolean
  payout_deduction_type: 'none' | 'fixed' | 'percentage'
  payout_deduction_value: string
  require_reconciliation_on_close: boolean
  reminder_days: number[]
  voting_required_for_rule_changes: boolean
  quorum_percent: number
  approval_threshold_percent: number
  allow_member_join_requests: boolean
  sms_enabled: boolean
  version: number
}

interface ApprovalPolicyItem {
  action: string
  required_count: number
  approver_roles: string[]
}

interface GroupDetail {
  id: string
  group_no: string
  name: string
  description: string | null
  status: string
  currency: string
  timezone: string
  contribution_amount: string
  frequency: string
  rounds_total: number
  start_date: string
  payout_method: string
  settings?: GroupSettingsDetail | null
}

interface AuditEntry {
  id: string
  action: string
  entity_type: string
  entity_id: string
  actor_user_id: string | null
  created_at: string
}

export function GroupsListPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { groups, setActiveGroupId, activeGroupId } = useAuth()
  const [inviteCode, setInviteCode] = useState('')

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold">{t('nav.groups')}</h1>
        <div className="flex flex-wrap items-center gap-2">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (inviteCode.trim()) navigate(`/join/${encodeURIComponent(inviteCode.trim())}`)
            }}
            className="flex gap-2"
          >
            <TextInput
              placeholder="Invite code"
              value={inviteCode}
              onChange={(e) => setInviteCode(e.target.value)}
              className="w-36"
            />
            <Button type="submit" variant="secondary">
              Join
            </Button>
          </form>
          <Link to="/groups/create">
            <Button>{t('groups.create')}</Button>
          </Link>
        </div>
      </div>

      {groups.length === 0 ? (
        <EmptyState
          title={t('groups.empty')}
          action={
            <Link to="/groups/create">
              <Button>{t('groups.create')}</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {groups.map((g) => (
            <Card
              key={g.group_id}
              title={g.group_name}
              actions={<StatusBadge namespace="group_status" value={g.status} />}
            >
              <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                #{g.group_no} • Role: <strong>{g.role}</strong> • Member #{g.member_no}
              </p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button
                  size="sm"
                  variant={activeGroupId === g.group_id ? 'secondary' : 'primary'}
                  onClick={() => {
                    setActiveGroupId(g.group_id)
                    navigate('/dashboard')
                  }}
                >
                  {activeGroupId === g.group_id ? 'Active' : 'Open dashboard'}
                </Button>
                <Link to={`/groups/${g.group_id}/settings`}>
                  <Button size="sm" variant="secondary">
                    {t('nav.settings')}
                  </Button>
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}

export function GroupCreatePage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { refreshMe, setActiveGroupId } = useAuth()
  const { pushToast } = useToast()

  const form = useForm<CreateGroupForm>({
    resolver: zodResolver(createGroupSchema),
    defaultValues: {
      name: '',
      description: '',
      currency: 'ETB',
      timezone: 'Africa/Addis_Ababa',
      contribution_amount: '1000.00',
      frequency: 'monthly',
      interval_days: null,
      schedule_calendar: 'gregorian',
      rounds_total: 6,
      start_date: '2026-12-01',
      due_offset_days: 3,
      grace_days: 2,
      payout_method: 'fixed_rotation',
    },
  })

  const createMutation = useMutation({
    mutationFn: (data: CreateGroupForm) =>
      apiClient.post<GroupDetail>('/api/v1/groups', {
        ...data,
        interval_days: data.frequency === 'custom_days' ? (data.interval_days ?? 10) : null,
      }),
    onSuccess: async (created) => {
      await refreshMe()
      setActiveGroupId(created.id)
      pushToast(`Group "${created.name}" created.`, 'success')
      navigate(`/groups/${created.id}/settings`)
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const freq = form.watch('frequency')

  return (
    <Card title={t('groups.create')}>
      <form
        onSubmit={form.handleSubmit((data) => createMutation.mutate(data))}
        className="grid gap-4 md:grid-cols-2"
      >
        <FormField label="Group name" error={form.formState.errors.name?.message}>
          <TextInput {...form.register('name')} placeholder="Unity Monthly Equb" />
        </FormField>
        <FormField label="Contribution amount" error={form.formState.errors.contribution_amount?.message}>
          <MoneyInput
            currency={form.watch('currency')}
            value={form.watch('contribution_amount')}
            onChange={(e) => form.setValue('contribution_amount', e.target.value)}
          />
        </FormField>
        <FormField label="Currency">
          <SelectInput {...form.register('currency')}>
            <option value="ETB">ETB</option>
            <option value="USD">USD</option>
          </SelectInput>
        </FormField>
        <FormField label="Frequency">
          <SelectInput {...form.register('frequency')}>
            <option value="weekly">Weekly</option>
            <option value="biweekly">Biweekly</option>
            <option value="monthly">Monthly</option>
            <option value="custom_days">Custom interval (days)</option>
          </SelectInput>
        </FormField>
        {freq === 'custom_days' && (
          <FormField label="Interval days">
            <TextInput
              type="number"
              min={1}
              max={365}
              value={form.watch('interval_days') ?? 10}
              onChange={(e) => form.setValue('interval_days', Number(e.target.value))}
            />
          </FormField>
        )}
        <FormField label="Schedule calendar">
          <SelectInput {...form.register('schedule_calendar')}>
            <option value="gregorian">{t('common.calendar.gregorian')}</option>
            <option value="ethiopian">{t('common.calendar.ethiopian')}</option>
          </SelectInput>
        </FormField>
        <FormField label="Start date" error={form.formState.errors.start_date?.message}>
          <DatePickerField
            value={form.watch('start_date')}
            onChange={(iso) => form.setValue('start_date', iso)}
          />
        </FormField>
        <FormField label="Total rounds">
          <TextInput
            type="number"
            min={2}
            max={500}
            value={form.watch('rounds_total')}
            onChange={(e) => form.setValue('rounds_total', Number(e.target.value))}
          />
        </FormField>
        <FormField label="Payout method">
          <SelectInput {...form.register('payout_method')}>
            <option value="fixed_rotation">Fixed rotation</option>
            <option value="random_draw">Random draw</option>
          </SelectInput>
        </FormField>
        <div className="md:col-span-2 flex gap-2">
          <Button type="submit" disabled={createMutation.isPending}>
            {t('common.actions.create')}
          </Button>
          <Button variant="secondary" onClick={() => navigate('/groups')}>
            {t('common.actions.cancel')}
          </Button>
        </div>
      </form>
    </Card>
  )
}

export function GroupSettingsPage() {
  const { groupId: paramGroupId } = useParams()
  const { activeGroupId, refreshMe, activeGroup } = useAuth()
  const groupId = paramGroupId ?? activeGroupId
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const qc = useQueryClient()

  const groupQuery = useQuery({
    queryKey: ['group', groupId],
    enabled: Boolean(groupId),
    queryFn: () => apiClient.get<GroupDetail>(`/api/v1/groups/${groupId}`),
  })

  const settingsQuery = useQuery({
    queryKey: ['group-settings', groupId],
    enabled: Boolean(groupId),
    queryFn: () => apiClient.get<GroupSettingsDetail>(`/api/v1/groups/${groupId}/settings`),
  })

  const policiesQuery = useQuery({
    queryKey: ['approval-policies', groupId],
    enabled: Boolean(groupId),
    queryFn: () =>
      apiClient.get<{ policies: ApprovalPolicyItem[] }>(
        `/api/v1/groups/${groupId}/approval-policies`,
      ),
  })

  const [draftSettings, setDraftSettings] = useState<Partial<GroupSettingsDetail>>({})
  const [draftPolicies, setDraftPolicies] = useState<ApprovalPolicyItem[] | null>(null)

  const activateMutation = useMutation({
    mutationFn: () => apiClient.post(`/api/v1/groups/${groupId}/activate`, {}),
    onSuccess: async () => {
      await refreshMe()
      await qc.invalidateQueries({ queryKey: ['group', groupId] })
      pushToast('Group activated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const saveSettingsMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      apiClient.patch<GroupSettingsDetail>(`/api/v1/groups/${groupId}/settings`, payload),
    onSuccess: () => {
      setDraftSettings({})
      void qc.invalidateQueries({ queryKey: ['group-settings', groupId] })
      void qc.invalidateQueries({ queryKey: ['group', groupId] })
      pushToast('Group rules updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const savePoliciesMutation = useMutation({
    mutationFn: (policies: ApprovalPolicyItem[]) =>
      apiClient.put(`/api/v1/groups/${groupId}/approval-policies`, { policies }),
    onSuccess: () => {
      setDraftPolicies(null)
      void qc.invalidateQueries({ queryKey: ['approval-policies', groupId] })
      pushToast('Approval policies updated.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (!groupId) return <EmptyState title={t('groups.empty')} />
  if (groupQuery.isLoading) return <LoadingState />
  if (groupQuery.isError || !groupQuery.data) {
    return <ErrorState onRetry={() => void groupQuery.refetch()} />
  }

  const g = groupQuery.data
  const s = settingsQuery.data ? { ...settingsQuery.data, ...draftSettings } : null
  const isOwner = activeGroup?.role === 'owner'
  const isDraft = g.status === 'draft'
  const policies = draftPolicies ?? policiesQuery.data?.policies ?? []

  return (
    <div className="space-y-6">
      <Card
        title={`${g.name} (#${g.group_no})`}
        actions={
          <div className="flex items-center gap-2">
            <StatusBadge namespace="group_status" value={g.status} />
            {isOwner && g.status !== 'draft' && (
              <Link to={`/groups/${g.id}/closure`}>
                <Button size="sm" variant="secondary">
                  {t('nav.closure')}
                </Button>
              </Link>
            )}
          </div>
        }
      >
        <dl className="grid gap-3 text-sm sm:grid-cols-3">
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Contribution</dt>
            <dd>
              <MoneyText value={g.contribution_amount} currency={g.currency} />
            </dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Frequency / Rounds</dt>
            <dd>
              {g.frequency} ({g.rounds_total} rounds)
            </dd>
          </div>
          <div>
            <dt style={{ color: 'var(--color-text-muted)' }}>Start Date</dt>
            <dd>
              <DateDisplay iso={g.start_date} />
            </dd>
          </div>
        </dl>

        {isDraft && isOwner && (
          <div className="mt-4">
            <Button onClick={() => activateMutation.mutate()} disabled={activateMutation.isPending}>
              {t('groups.activate')}
            </Button>
          </div>
        )}
      </Card>

      {s && (
        <Card title={t('settings.groupRules')}>
          {!isDraft && (
            <p className="mb-3 text-xs" style={{ color: 'var(--color-text-muted)' }}>
              Active groups update rules via{' '}
              <Link to="/rule-changes" className="underline">
                {t('nav.ruleChanges')}
              </Link>
              .
            </p>
          )}
          <form
            className="grid gap-4 text-sm sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault()
              saveSettingsMutation.mutate({
                penalty_enabled: s.penalty_enabled,
                penalty_recurring: s.penalty_recurring,
                allow_partial_payments: s.allow_partial_payments,
                payout_requires_full_collection: s.payout_requires_full_collection,
                require_reconciliation_on_close: s.require_reconciliation_on_close,
                voting_required_for_rule_changes: s.voting_required_for_rule_changes,
                quorum_percent: s.quorum_percent,
                approval_threshold_percent: s.approval_threshold_percent,
                allow_member_join_requests: s.allow_member_join_requests,
                sms_enabled: s.sms_enabled,
                version: settingsQuery.data!.version,
              })
            }}
          >
            {(
              [
                ['penalty_enabled', 'Enable late payment penalties'],
                ['penalty_recurring', 'Recurring weekly penalties'],
                ['allow_partial_payments', 'Allow partial payments'],
                ['payout_requires_full_collection', 'Require full round collection for payout'],
                ['require_reconciliation_on_close', 'Require reconciliation on round close'],
                ['voting_required_for_rule_changes', 'Require member vote for rule changes'],
                ['allow_member_join_requests', 'Allow member join requests'],
                ['sms_enabled', 'Enable SMS notifications'],
              ] as const
            ).map(([field, label]) => (
              <label key={field} className="flex items-center gap-2">
                <input
                  type="checkbox"
                  disabled={!isDraft || !isOwner}
                  checked={Boolean(s[field])}
                  onChange={(e) =>
                    setDraftSettings((prev) => ({ ...prev, [field]: e.target.checked }))
                  }
                />
                <span>{label}</span>
              </label>
            ))}

            <FormField label="Quorum (%)" htmlFor="settings-quorum">
              <TextInput
                id="settings-quorum"
                type="number"
                min={1}
                max={100}
                disabled={!isDraft || !isOwner}
                value={s.quorum_percent}
                onChange={(e) =>
                  setDraftSettings((p) => ({ ...p, quorum_percent: Number(e.target.value) }))
                }
              />
            </FormField>
            <FormField label="Approval threshold (%)" htmlFor="settings-threshold">
              <TextInput
                id="settings-threshold"
                type="number"
                min={1}
                max={100}
                disabled={!isDraft || !isOwner}
                value={s.approval_threshold_percent}
                onChange={(e) =>
                  setDraftSettings((p) => ({
                    ...p,
                    approval_threshold_percent: Number(e.target.value),
                  }))
                }
              />
            </FormField>
            {isDraft && isOwner && (
              <div className="sm:col-span-2">
                <Button type="submit" disabled={saveSettingsMutation.isPending}>
                  {t('settings.saveRules')}
                </Button>
              </div>
            )}
          </form>
        </Card>
      )}

      {policies.length > 0 && (
        <Card title={t('settings.approvalPolicies')}>
          <div className="space-y-3 text-sm">
            {policies.map((pol, idx) => (
              <div
                key={pol.action}
                className="flex flex-wrap items-center justify-between gap-3 border-b pb-2 last:border-b-0"
              >
                <div>
                  <div className="font-medium">{pol.action}</div>
                  <div className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
                    Approvers: {pol.approver_roles.join(', ')}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs">Required signatures:</span>
                  <TextInput
                    aria-label={`Required signatures for ${pol.action}`}
                    type="number"
                    className="w-20"
                    min={1}
                    max={5}
                    disabled={!isDraft || !isOwner}
                    value={pol.required_count}
                    onChange={(e) => {
                      const next = policies.map((p, i) =>
                        i === idx ? { ...p, required_count: Number(e.target.value) || 1 } : p,
                      )
                      setDraftPolicies(next)
                    }}
                  />
                </div>
              </div>
            ))}
            {isDraft && isOwner && (
              <Button
                size="sm"
                onClick={() => savePoliciesMutation.mutate(policies)}
                disabled={savePoliciesMutation.isPending}
              >
                {t('settings.savePolicies')}
              </Button>
            )}
          </div>
        </Card>
      )}
    </div>
  )
}

export function AuditLogsPage() {
  const { activeGroupId } = useAuth()
  const { t } = useTranslation()

  const query = useInfiniteQuery({
    queryKey: ['audit-logs', activeGroupId],
    enabled: Boolean(activeGroupId),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) =>
      apiClient.get<{ items: AuditEntry[]; next_cursor: string | null }>(
        `/api/v1/groups/${activeGroupId}/audit-logs`,
        { query: { limit: 25, cursor: pageParam } },
      ),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })

  const rows = query.data?.pages.flatMap((p) => p.items) ?? []

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">{t('nav.auditLogs')}</h1>
      <DataTable
        rows={rows}
        rowKey={(r) => r.id}
        isLoading={query.isLoading}
        error={query.isError ? extractApiErrorMessage(query.error, t) : null}
        onRetry={() => void query.refetch()}
        hasMore={query.hasNextPage}
        onLoadMore={() => void query.fetchNextPage()}
        isFetchingMore={query.isFetchingNextPage}
        columns={[
          { key: 'action', header: 'Action', render: (r) => <code>{r.action}</code> },
          {
            key: 'entity',
            header: 'Entity',
            render: (r) => `${r.entity_type} (${r.entity_id.slice(0, 8)})`,
          },
          {
            key: 'when',
            header: 'When',
            render: (r) => <DateDisplay iso={r.created_at} withTime />,
          },
        ]}
      />
    </div>
  )
}
