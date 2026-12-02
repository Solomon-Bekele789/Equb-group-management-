import { formatMoney } from '@/lib/money'

export function MoneyText({
  value,
  currency = 'ETB',
  showCurrency = true,
  className = '',
}: {
  value: string | null | undefined
  currency?: string
  showCurrency?: boolean
  className?: string
}) {
  return (
    <span className={`tabular-nums font-medium ${className}`}>
      {formatMoney(value, currency, showCurrency)}
    </span>
  )
}
