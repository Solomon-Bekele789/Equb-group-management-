import { AlertTriangle, RefreshCw, ShieldAlert, WifiOff } from 'lucide-react'
import { useTranslation } from 'react-i18next'

export function LoadingState({ label }: { label?: string }) {
  const { t } = useTranslation()
  return (
    <div role="status" className="space-y-3 py-6">
      <span className="sr-only">{label ?? t('common.states.loading')}</span>
      <div
        className="h-6 w-48 animate-pulse rounded"
        style={{ backgroundColor: 'var(--color-surface-alt)' }}
      />
      <div
        className="h-24 w-full animate-pulse rounded-[var(--radius-card)]"
        style={{ backgroundColor: 'var(--color-surface-alt)' }}
      />
      <div
        className="h-24 w-full animate-pulse rounded-[var(--radius-card)]"
        style={{ backgroundColor: 'var(--color-surface-alt)' }}
      />
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title?: string
  description?: string
  action?: React.ReactNode
}) {
  const { t } = useTranslation()
  return (
    <div
      className="flex flex-col items-center justify-center rounded-[var(--radius-card)] border px-6 py-12 text-center"
      style={{
        backgroundColor: 'var(--color-surface)',
        borderColor: 'var(--color-border)',
      }}
    >
      <p className="text-base font-semibold">{title ?? t('common.states.empty')}</p>
      {description && (
        <p className="mt-1 max-w-md text-sm" style={{ color: 'var(--color-text-muted)' }}>
          {description}
        </p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({
  message,
  onRetry,
}: {
  message?: string
  onRetry?: () => void
}) {
  const { t } = useTranslation()
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center rounded-[var(--radius-card)] border px-6 py-10 text-center"
      style={{
        backgroundColor: 'var(--color-surface)',
        borderColor: 'var(--color-danger)',
      }}
    >
      <AlertTriangle className="mb-2 h-8 w-8" style={{ color: 'var(--color-danger)' }} />
      <p className="text-sm font-medium">{message ?? t('common.states.error')}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-2 rounded-[var(--radius-control)] px-4 py-2 text-sm font-medium"
          style={{
            backgroundColor: 'var(--color-primary)',
            color: 'var(--color-on-primary)',
          }}
        >
          <RefreshCw className="h-4 w-4" />
          {t('common.actions.retry')}
        </button>
      )}
    </div>
  )
}

export function ForbiddenState({ message }: { message?: string }) {
  const { t } = useTranslation()
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center rounded-[var(--radius-card)] border px-6 py-12 text-center"
      style={{
        backgroundColor: 'var(--color-surface)',
        borderColor: 'var(--color-border)',
      }}
    >
      <ShieldAlert className="mb-2 h-8 w-8" style={{ color: 'var(--color-warning)' }} />
      <p className="text-base font-semibold">{message ?? t('common.states.forbidden')}</p>
    </div>
  )
}

export function OfflineBanner({ offline }: { offline: boolean }) {
  const { t } = useTranslation()
  if (!offline) return null
  return (
    <div
      role="status"
      className="flex items-center justify-center gap-2 px-4 py-2 text-xs font-medium"
      style={{
        backgroundColor: 'var(--color-warning)',
        color: '#FFFFFF',
      }}
    >
      <WifiOff className="h-3.5 w-3.5" />
      <span>{t('common.states.offline')}</span>
    </div>
  )
}
