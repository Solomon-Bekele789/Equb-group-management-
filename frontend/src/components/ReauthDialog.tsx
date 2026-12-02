import * as Dialog from '@radix-ui/react-dialog'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Button, FormField, TextInput } from './ui'
import { useAuth } from '@/contexts/AuthContext'

export function ReauthDialog() {
  const { t } = useTranslation()
  const { reauthOpen, submitReauthPassword, cancelReauth } = useAuth()
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    const msg = await submitReauthPassword(password)
    setBusy(false)
    if (msg) {
      setErr(msg)
    } else {
      setPassword('')
      setErr(null)
    }
  }

  return (
    <Dialog.Root
      open={reauthOpen}
      onOpenChange={(open) => {
        if (!open) cancelReauth()
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/45" />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-50 w-full max-w-sm -translate-x-1/2 -translate-y-1/2 rounded-[var(--radius-card)] border p-6 shadow-xl"
          style={{
            backgroundColor: 'var(--color-surface)',
            borderColor: 'var(--color-border)',
            color: 'var(--color-text)',
          }}
        >
          <Dialog.Title className="text-base font-semibold">
            {t('auth.reauth.title')}
          </Dialog.Title>
          <Dialog.Description
            className="mt-1 text-sm"
            style={{ color: 'var(--color-text-muted)' }}
          >
            {t('auth.reauth.description')}
          </Dialog.Description>
          <form onSubmit={(e) => void handleSubmit(e)} className="mt-4 space-y-4">
            <FormField
              label={t('auth.login.password')}
              htmlFor="reauth-password"
              error={err ?? undefined}
            >
              <TextInput
                id="reauth-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoFocus
              />
            </FormField>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={cancelReauth} disabled={busy}>
                {t('common.actions.cancel')}
              </Button>
              <Button type="submit" disabled={busy}>
                {t('common.actions.confirm')}
              </Button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
