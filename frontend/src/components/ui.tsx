import { type ButtonHTMLAttributes, type ReactNode } from 'react'

export function Card({
  title,
  actions,
  children,
  className = '',
}: {
  title?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section
      className={`rounded-[var(--radius-card)] border p-5 ${className}`}
      style={{
        backgroundColor: 'var(--color-surface)',
        borderColor: 'var(--color-border)',
      }}
    >
      {(title || actions) && (
        <header className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-base font-semibold">{title}</h2>}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  )
}

export function Button({
  variant = 'primary',
  size = 'md',
  className = '',
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
  size?: 'sm' | 'md'
}) {
  const styles =
    variant === 'primary'
      ? { backgroundColor: 'var(--color-primary)', color: 'var(--color-on-primary)', border: 'none' }
      : variant === 'danger'
        ? { backgroundColor: 'var(--color-danger)', color: '#FFFFFF', border: 'none' }
        : variant === 'secondary'
          ? {
              backgroundColor: 'var(--color-surface)',
              color: 'var(--color-text)',
              border: '1px solid var(--color-border)',
            }
          : { backgroundColor: 'transparent', color: 'var(--color-text)', border: 'none' }

  const pad = size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-4 py-2 text-sm'
  return (
    <button
      type="button"
      className={`inline-flex items-center justify-center gap-2 rounded-[var(--radius-control)] font-medium transition-opacity disabled:cursor-not-allowed disabled:opacity-50 ${pad} ${className}`}
      style={styles}
      {...props}
    >
      {children}
    </button>
  )
}

export function FormField({
  label,
  htmlFor,
  error,
  hint,
  children,
}: {
  label: string
  htmlFor?: string
  error?: string
  hint?: string
  children: ReactNode
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium">
        {label}
      </label>
      {children}
      {hint && !error && (
        <p className="text-xs" style={{ color: 'var(--color-text-muted)' }}>
          {hint}
        </p>
      )}
      {error && (
        <p role="alert" className="text-xs" style={{ color: 'var(--color-danger)' }}>
          {error}
        </p>
      )}
    </div>
  )
}

export function TextInput({
  error,
  className = '',
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { error?: string }) {
  return (
    <input
      className={`w-full rounded-[var(--radius-control)] border px-3 py-2 text-sm outline-none ${className}`}
      style={{
        backgroundColor: 'var(--color-surface)',
        borderColor: error ? 'var(--color-danger)' : 'var(--color-border)',
      }}
      {...props}
    />
  )
}

export function SelectInput({
  error,
  className = '',
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement> & { error?: string }) {
  return (
    <select
      className={`w-full rounded-[var(--radius-control)] border px-3 py-2 text-sm outline-none ${className}`}
      style={{
        backgroundColor: 'var(--color-surface)',
        borderColor: error ? 'var(--color-danger)' : 'var(--color-border)',
      }}
      {...props}
    >
      {children}
    </select>
  )
}
