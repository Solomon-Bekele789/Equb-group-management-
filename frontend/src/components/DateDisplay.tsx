import { useAuth } from '@/contexts/AuthContext'
import { formatCalendarDate, formatCalendarDateTime } from '@/lib/calendar'

export function DateDisplay({
  iso,
  withTime = false,
  timeZone,
}: {
  iso: string | null | undefined
  withTime?: boolean
  timeZone?: string
}) {
  const { calendar, language } = useAuth()
  const formatted = withTime
    ? formatCalendarDateTime(iso, calendar, language, timeZone)
    : formatCalendarDate(iso, calendar, language)
  return <time dateTime={iso ?? undefined}>{formatted}</time>
}
