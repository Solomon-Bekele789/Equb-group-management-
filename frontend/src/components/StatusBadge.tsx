import { useTranslation } from 'react-i18next'

export type StatusNamespace =
  | 'group_status'
  | 'membership_status'
  | 'round_status'
  | 'payment_state'
  | 'payment_status'
  | 'payout_status'
  | 'approval_status'
  | 'penalty_status'

const TONE_MAP: Record<string, { bg: string; fg: string; border: string }> = {
  active: { bg: '#E3F3EC', fg: '#0F6B4F', border: '#A7DFC7' },
  open: { bg: '#E3F3EC', fg: '#0F6B4F', border: '#A7DFC7' },
  paid: { bg: '#E8F5E9', fg: '#2E7D32', border: '#A5D6A7' },
  verified: { bg: '#E8F5E9', fg: '#2E7D32', border: '#A5D6A7' },
  approved: { bg: '#E8F5E9', fg: '#2E7D32', border: '#A5D6A7' },
  completed: { bg: '#E8F5E9', fg: '#2E7D32', border: '#A5D6A7' },
  waived: { bg: '#E3F2FD', fg: '#1565C0', border: '#90CAF9' },
  pending: { bg: '#FFF8E1', fg: '#9A5B00', border: '#FFE082' },
  submitted: { bg: '#E3F2FD', fg: '#1565C0', border: '#90CAF9' },
  partial: { bg: '#FFF8E1', fg: '#9A5B00', border: '#FFE082' },
  late: { bg: '#FFF3E0', fg: '#9A5B00', border: '#FFCC80' },
  scheduled: { bg: '#EEF1F3', fg: '#5A6670', border: '#D5DBE0' },
  draft: { bg: '#EEF1F3', fg: '#5A6670', border: '#D5DBE0' },
  closed: { bg: '#EEF1F3', fg: '#5A6670', border: '#D5DBE0' },
  archived: { bg: '#EEF1F3', fg: '#5A6670', border: '#D5DBE0' },
  overdue: { bg: '#FFEBEE', fg: '#C62828', border: '#EF9A9A' },
  rejected: { bg: '#FFEBEE', fg: '#C62828', border: '#EF9A9A' },
  reversed: { bg: '#FFEBEE', fg: '#C62828', border: '#EF9A9A' },
  applied: { bg: '#FFEBEE', fg: '#C62828', border: '#EF9A9A' },
  suspended: { bg: '#FFEBEE', fg: '#C62828', border: '#EF9A9A' },
  removed: { bg: '#FFEBEE', fg: '#C62828', border: '#EF9A9A' },
  cancelled: { bg: '#EEF1F3', fg: '#5A6670', border: '#D5DBE0' },
  expired: { bg: '#EEF1F3', fg: '#5A6670', border: '#D5DBE0' },
}

export function StatusBadge({
  namespace,
  value,
}: {
  namespace: StatusNamespace
  value: string
}) {
  const { t } = useTranslation()
  const key = `status.${namespace}.${value}`
  const tone = TONE_MAP[value] ?? { bg: '#EEF1F3', fg: '#1B1F23', border: '#D5DBE0' }
  return (
    <span
      className="inline-flex items-center rounded-[var(--radius-pill)] border px-2.5 py-0.5 text-xs font-semibold capitalize"
      style={{
        backgroundColor: tone.bg,
        color: tone.fg,
        borderColor: tone.border,
      }}
    >
      {t(key, { defaultValue: value.replace(/_/g, ' ') })}
    </span>
  )
}
