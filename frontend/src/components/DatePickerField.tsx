import { useAuth } from '@/contexts/AuthContext'
import {
  ethiopianDaysInMonth,
  ethiopianToGregorianIso,
  getEthiopianMonthName,
  gregorianIsoToEthiopian,
} from '@/lib/calendar'

export function DatePickerField({
  value,
  onChange,
  id,
  error,
}: {
  value: string
  onChange: (isoDate: string) => void
  id?: string
  error?: string
}) {
  const { calendar, language } = useAuth()

  if (calendar === 'ethiopian') {
    const safeIso = /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '2026-12-01'
    const eth = gregorianIsoToEthiopian(safeIso)
    const maxDay = ethiopianDaysInMonth(eth.year, eth.month)

    const updateEth = (nextY: number, nextM: number, nextD: number) => {
      const clampedD = Math.min(Math.max(1, nextD), ethiopianDaysInMonth(nextY, nextM))
      onChange(ethiopianToGregorianIso(nextY, nextM, clampedD))
    }

    return (
      <div>
        <div className="grid grid-cols-3 gap-2">
          <input
            aria-label="Ethiopian day"
            type="number"
            min={1}
            max={maxDay}
            value={eth.day}
            onChange={(e) => updateEth(eth.year, eth.month, Number(e.target.value) || 1)}
            className="rounded-[var(--radius-control)] border px-2 py-2 text-sm"
            style={{ backgroundColor: 'var(--color-surface)' }}
          />
          <select
            aria-label="Ethiopian month"
            value={eth.month}
            onChange={(e) => updateEth(eth.year, Number(e.target.value), eth.day)}
            className="rounded-[var(--radius-control)] border px-2 py-2 text-sm"
            style={{ backgroundColor: 'var(--color-surface)' }}
          >
            {Array.from({ length: 13 }, (_, idx) => idx + 1).map((m) => (
              <option key={m} value={m}>
                {getEthiopianMonthName(m, language)}
              </option>
            ))}
          </select>
          <input
            aria-label="Ethiopian year"
            type="number"
            min={1990}
            max={2100}
            value={eth.year}
            onChange={(e) => updateEth(Number(e.target.value) || eth.year, eth.month, eth.day)}
            className="rounded-[var(--radius-control)] border px-2 py-2 text-sm"
            style={{ backgroundColor: 'var(--color-surface)' }}
          />
        </div>
        <p className="mt-1 text-xs" style={{ color: 'var(--color-text-muted)' }}>
          GC: {safeIso}
        </p>
        {error && (
          <p role="alert" className="mt-1 text-xs" style={{ color: 'var(--color-danger)' }}>
            {error}
          </p>
        )}
      </div>
    )
  }

  return (
    <div>
      <input
        id={id}
        type="date"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-[var(--radius-control)] border px-3 py-2 text-sm"
        style={{
          backgroundColor: 'var(--color-surface)',
          borderColor: error ? 'var(--color-danger)' : 'var(--color-border)',
        }}
      />
      {error && (
        <p role="alert" className="mt-1 text-xs" style={{ color: 'var(--color-danger)' }}>
          {error}
        </p>
      )}
    </div>
  )
}
