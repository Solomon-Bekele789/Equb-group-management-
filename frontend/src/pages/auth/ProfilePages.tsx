import { useMutation, useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'

import { apiClient } from '@/api/client'
import { FileUploadField } from '@/components/FileUploadField'
import { ErrorState, LoadingState } from '@/components/PageState'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

interface DeviceItem {
  id: string
  platform: 'android' | 'ios' | 'web'
  token: string
  app_version: string | null
  created_at: string
}

export function ProfilePage() {
  const { t } = useTranslation()
  const { user, refreshMe } = useAuth()
  const { pushToast } = useToast()

  const [displayName, setDisplayName] = useState(user?.display_name ?? '')
  const [phone, setPhone] = useState(user?.phone ?? '')
  const [language, setLanguage] = useState<'en' | 'am'>(user?.language ?? 'en')
  const [calendar, setCalendar] = useState<'gregorian' | 'ethiopian'>(user?.calendar ?? 'gregorian')

  const updateMutation = useMutation({
    mutationFn: () =>
      apiClient.patch('/api/v1/me', {
        display_name: displayName,
        phone: phone || null,
        language,
        calendar,
      }),
    onSuccess: async () => {
      await refreshMe()
      pushToast('Profile saved.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const handleAvatarUpload = async (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    try {
      await apiClient.upload('/api/v1/me/avatar', fd)
      await refreshMe()
      pushToast('Avatar updated.', 'success')
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    updateMutation.mutate()
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.profile')}</h1>
        <div className="flex gap-2">
          <Link to="/verify-phone">
            <Button variant="secondary" size="sm">
              {t('auth.verifyPhone.title')}
            </Button>
          </Link>
          <Link to="/profile/devices">
            <Button variant="secondary" size="sm">
              {t('profile.devices')}
            </Button>
          </Link>
          <Link to="/profile/export">
            <Button variant="secondary" size="sm">
              {t('profile.export')}
            </Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Profile details">
          <form onSubmit={onSubmit} className="space-y-4">
            <FormField label={t('auth.register.displayName')} htmlFor="pf-name">
              <TextInput
                id="pf-name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                required
              />
            </FormField>
            <FormField label={t('auth.register.phone')} htmlFor="pf-phone">
              <TextInput
                id="pf-phone"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+251911223344"
              />
            </FormField>
            <FormField label="Language" htmlFor="pf-lang">
              <SelectInput
                id="pf-lang"
                value={language}
                onChange={(e) => setLanguage(e.target.value === 'am' ? 'am' : 'en')}
              >
                <option value="en">{t('common.language.en')}</option>
                <option value="am">{t('common.language.am')}</option>
              </SelectInput>
            </FormField>
            <FormField label="Calendar" htmlFor="pf-cal">
              <SelectInput
                id="pf-cal"
                value={calendar}
                onChange={(e) =>
                  setCalendar(e.target.value === 'ethiopian' ? 'ethiopian' : 'gregorian')
                }
              >
                <option value="gregorian">{t('common.calendar.gregorian')}</option>
                <option value="ethiopian">{t('common.calendar.ethiopian')}</option>
              </SelectInput>
            </FormField>
            <Button type="submit" disabled={updateMutation.isPending}>
              {t('common.actions.save')}
            </Button>
          </form>
        </Card>

        <Card title="Profile photo">
          {user?.avatar_url && (
            <img
              src={user.avatar_url}
              alt={user.display_name}
              className="mb-4 h-24 w-24 rounded-full object-cover"
            />
          )}
          <FileUploadField
            allowPdf={false}
            accept="image/jpeg,image/png,image/webp"
            label="Upload avatar (JPEG, PNG, WebP)"
            onFileSelected={handleAvatarUpload}
          />
        </Card>
      </div>
    </div>
  )
}

export function ProfileDevicesPage() {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const [token, setToken] = useState('')

  const exportQuery = useQuery({
    queryKey: ['me-export-devices'],
    queryFn: () =>
      apiClient.get<{ devices?: DeviceItem[] }>('/api/v1/me/export'),
  })

  const registerMutation = useMutation({
    mutationFn: () =>
      apiClient.post<DeviceItem>('/api/v1/me/devices', {
        platform: 'web',
        token,
        app_version: '1.0.0',
      }),
    onSuccess: () => {
      setToken('')
      void exportQuery.refetch()
      pushToast('Device registered.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  const revokeMutation = useMutation({
    mutationFn: (devToken: string) =>
      apiClient.delete(`/api/v1/me/devices/${encodeURIComponent(devToken)}`),
    onSuccess: () => {
      void exportQuery.refetch()
      pushToast('Device revoked.', 'success')
    },
    onError: (err) => pushToast(extractApiErrorMessage(err, t), 'error'),
  })

  if (exportQuery.isLoading) return <LoadingState />
  if (exportQuery.isError) return <ErrorState onRetry={() => void exportQuery.refetch()} />

  const devices = exportQuery.data?.devices ?? []

  return (
    <Card title={t('profile.devices')}>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          registerMutation.mutate()
        }}
        className="mb-6 flex flex-wrap gap-2"
      >
        <TextInput
          placeholder="Push token"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          className="max-w-sm"
          required
        />
        <Button type="submit" disabled={registerMutation.isPending}>
          Register web token
        </Button>
      </form>
      <div className="space-y-2">
        {devices.map((d) => (
          <div key={d.id} className="flex items-center justify-between rounded border p-3 text-sm">
            <span>
              <strong>{d.platform}</strong> — {d.token.slice(0, 24)}...
            </span>
            <Button
              variant="danger"
              size="sm"
              onClick={() => revokeMutation.mutate(d.token)}
            >
              Revoke
            </Button>
          </div>
        ))}
      </div>
    </Card>
  )
}

export function ProfileExportPage() {
  const { t } = useTranslation()
  const exportQuery = useQuery({
    queryKey: ['me-export'],
    queryFn: () => apiClient.get<Record<string, unknown>>('/api/v1/me/export'),
  })

  if (exportQuery.isLoading) return <LoadingState />
  if (exportQuery.isError) return <ErrorState onRetry={() => void exportQuery.refetch()} />

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(exportQuery.data, null, 2)], {
      type: 'application/json',
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'equb-my-data.json'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <Card
      title={t('profile.export')}
      actions={
        <Button size="sm" onClick={downloadJson}>
          Download JSON
        </Button>
      }
    >
      <pre className="max-h-96 overflow-auto rounded p-3 text-xs" style={{ backgroundColor: 'var(--color-surface-alt)' }}>
        {JSON.stringify(exportQuery.data, null, 2)}
      </pre>
    </Card>
  )
}
