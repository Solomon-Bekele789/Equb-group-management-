import { type InputHTMLAttributes } from 'react'

export interface MoneyInputProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type' | 'inputMode'> {
  currency?: string
  error?: string
}

export function MoneyInput({ currency = 'ETB', error, className = '', ...props }: MoneyInputProps) {
  return (
    <div>
      <div
        className="flex items-center rounded-[var(--radius-control)] border"
        style={{
          backgroundColor: 'var(--color-surface)',
          borderColor: error ? 'var(--color-danger)' : 'var(--color-border)',
        }}
      >
        <input
          type="text"
          inputMode="decimal"
          placeholder="0.00"
          className={`tabular-nums w-full bg-transparent px-3 py-2 text-sm outline-none ${className}`}
          {...props}
        />
        <span
          className="border-l px-2.5 text-xs font-semibold"
          style={{ color: 'var(--color-text-muted)' }}
        >
          {currency}
        </span>
      </div>
      {error && (
        <p role="alert" className="mt-1 text-xs" style={{ color: 'var(--color-danger)' }}>
          {error}
        </p>
      )}
    </div>
  )
}
