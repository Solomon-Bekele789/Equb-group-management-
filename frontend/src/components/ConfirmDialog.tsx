import * as Dialog from '@radix-ui/react-dialog'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button, FormField, TextInput } from './ui'

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  danger = false,
  requireReason = false,
  minReasonLength = 5,
  reasonLabel = 'Reason',
  onConfirm,
  isPending = false,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: string
  confirmLabel?: string
  danger?: boolean
  requireReason?: boolean
  minReasonLength?: number
  reasonLabel?: string
  onConfirm: (reason?: string) => unknown | Promise<unknown>
  isPending?: boolean
}) {
  const { t } = useTranslation()
  const [reason, setReason] = useState('')
  const [err, setErr] = useState<string | null>(null)

  const handleConfirm = async () => {
    const trimmed = reason.trim()
    if (requireReason && trimmed.length < minReasonLength) {
      setErr(`Please enter at least ${minReasonLength} characters.`)
      return
    }
    setErr(null)
    await onConfirm(trimmed || undefined)
    setReason('')
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/45" />
        <Dialog.Content
          className="fixed left-1/2 top-1/2 z-50 w-full max-w-md -translate-x-1/2 -translate-y-1/2 rounded-[var(--radius-card)] border p-6 shadow-xl"
          style={{
            backgroundColor: 'var(--color-surface)',
            borderColor: 'var(--color-border)',
            color: 'var(--color-text)',
          }}
        >
          <Dialog.Title className="text-base font-semibold">{title}</Dialog.Title>
          <Dialog.Description
            className="mt-2 text-sm"
            style={{ color: 'var(--color-text-muted)' }}
          >
            {description}
          </Dialog.Description>

          {requireReason && (
            <div className="mt-4">
              <FormField label={reasonLabel} htmlFor="confirm-reason" error={err ?? undefined}>
                <TextInput
                  id="confirm-reason"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  error={err ?? undefined}
                />
              </FormField>
            </div>
          )}

          <div className="mt-6 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => onOpenChange(false)} disabled={isPending}>
              {t('common.actions.cancel')}
            </Button>
            <Button
              variant={danger ? 'danger' : 'primary'}
              onClick={() => void handleConfirm()}
              disabled={isPending}
            >
              {confirmLabel ?? t('common.actions.confirm')}
            </Button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
