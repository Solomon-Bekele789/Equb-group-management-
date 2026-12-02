import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'

export interface ToastItem {
  id: string
  title: string
  variant: 'success' | 'error' | 'info'
}

interface ToastContextValue {
  toasts: ToastItem[]
  pushToast: (title: string, variant?: ToastItem['variant']) => void
  dismissToast: (id: string) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const pushToast = useCallback(
    (title: string, variant: ToastItem['variant'] = 'info') => {
      const id = crypto.randomUUID()
      setToasts((prev) => [...prev, { id, title, variant }])
      window.setTimeout(() => {
        dismissToast(id)
      }, 4500)
    },
    [dismissToast],
  )

  return (
    <ToastContext.Provider value={{ toasts, pushToast, dismissToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-50 flex max-w-sm flex-col gap-2"
      >
        {toasts.map((t) => (
          <div
            key={t.id}
            role="status"
            className="flex items-center justify-between gap-3 rounded-[var(--radius-card)] border px-4 py-3 text-sm font-medium shadow-lg"
            style={{
              backgroundColor: 'var(--color-surface)',
              borderColor:
                t.variant === 'error'
                  ? 'var(--color-danger)'
                  : t.variant === 'success'
                    ? 'var(--color-success)'
                    : 'var(--color-border)',
              color: 'var(--color-text)',
            }}
          >
            <span>{t.title}</span>
            <button
              type="button"
              onClick={() => dismissToast(t.id)}
              aria-label="Dismiss"
              className="text-xs opacity-70 hover:opacity-100"
            >
              ✕
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used within ToastProvider')
  return ctx
}
