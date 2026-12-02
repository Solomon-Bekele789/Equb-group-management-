/**
 * Ethiopian <-> Gregorian bidirectional calendar conversion (D01 §8, D04 §6).
 * Matches backend/app/core/calendar.py and packages/contracts/test-vectors/calendar.json.
 */

export interface EthiopianDate {
  year: number
  month: number
  day: number
}

export type CalendarPreference = 'gregorian' | 'ethiopian'

const REF_GREG_MS = Date.UTC(2023, 8, 12) // 2023-09-12 = 1 Meskerem 2016 EE
const REF_ETH_YEAR = 2016
const MS_PER_DAY = 86_400_000

const ETHIOPIAN_MONTHS_EN = [
  'Meskerem',
  'Tikimt',
  'Hidar',
  'Tahsas',
  'Tir',
  'Yekatit',
  'Megabit',
  'Miazia',
  'Ginbot',
  'Sene',
  'Hamle',
  'Nehase',
  'Pagume',
] as const

const ETHIOPIAN_MONTHS_AM = [
  'መስከረም',
  'ጥቅምት',
  'ኅዳር',
  'ታኅሣሥ',
  'ጥር',
  'የካቲት',
  'መጋቢት',
  'ሚያዝያ',
  'ግንቦት',
  'ሰኔ',
  'ሐምሌ',
  'ነሐሴ',
  'ጳጉሜን',
] as const

export function isEthiopianLeapYear(year: number): boolean {
  return ((year % 4) + 4) % 4 === 3
}

export function ethiopianDaysInMonth(year: number, month: number): number {
  if (month < 13) return 30
  return isEthiopianLeapYear(year) ? 6 : 5
}

export function ethiopianDaysInYear(year: number): number {
  return isEthiopianLeapYear(year) ? 366 : 365
}

export function parseIsoDateUTC(isoDate: string): number {
  const datePart = isoDate.slice(0, 10)
  const parts = datePart.split('-')
  if (parts.length !== 3) {
    throw new Error(`Invalid ISO date string: ${isoDate}`)
  }
  const y = Number(parts[0])
  const m = Number(parts[1])
  const d = Number(parts[2])
  return Date.UTC(y, m - 1, d)
}

export function formatIsoDateUTC(ms: number): string {
  const dt = new Date(ms)
  const y = String(dt.getUTCFullYear()).padStart(4, '0')
  const m = String(dt.getUTCMonth() + 1).padStart(2, '0')
  const d = String(dt.getUTCDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function ethiopianToGregorianIso(year: number, month: number, day: number): string {
  if (month < 1 || month > 13) {
    throw new Error(`Invalid Ethiopian month: ${month}`)
  }
  const maxDays = ethiopianDaysInMonth(year, month)
  if (day < 1 || day > maxDays) {
    throw new Error(`Invalid Ethiopian day ${day} for ${year}-${month}`)
  }
  let days = 0
  if (year >= REF_ETH_YEAR) {
    for (let y = REF_ETH_YEAR; y < year; y += 1) {
      days += ethiopianDaysInYear(y)
    }
  } else {
    for (let y = year; y < REF_ETH_YEAR; y += 1) {
      days -= ethiopianDaysInYear(y)
    }
  }
  days += (month - 1) * 30 + (day - 1)
  return formatIsoDateUTC(REF_GREG_MS + days * MS_PER_DAY)
}

export function gregorianIsoToEthiopian(isoDate: string): EthiopianDate {
  const gregMs = parseIsoDateUTC(isoDate)
  let days = Math.round((gregMs - REF_GREG_MS) / MS_PER_DAY)
  let year = REF_ETH_YEAR

  if (days >= 0) {
    while (true) {
      const yLen = ethiopianDaysInYear(year)
      if (days < yLen) break
      days -= yLen
      year += 1
    }
  } else {
    while (days < 0) {
      year -= 1
      days += ethiopianDaysInYear(year)
    }
  }

  const month = 1 + Math.floor(days / 30)
  const day = 1 + (days % 30)
  return { year, month, day }
}

export function getEthiopianMonthName(month: number, lang: 'en' | 'am' = 'en'): string {
  const table = lang === 'am' ? ETHIOPIAN_MONTHS_AM : ETHIOPIAN_MONTHS_EN
  return table[month - 1] ?? String(month)
}

export function formatCalendarDate(
  isoDate: string | null | undefined,
  calendar: CalendarPreference,
  lang: 'en' | 'am' = 'en',
): string {
  if (!isoDate) return '—'
  if (calendar === 'ethiopian') {
    const eth = gregorianIsoToEthiopian(isoDate)
    const mName = getEthiopianMonthName(eth.month, lang)
    return `${eth.day} ${mName} ${eth.year}`
  }
  const ms = parseIsoDateUTC(isoDate)
  return new Intl.DateTimeFormat(lang === 'am' ? 'am-ET' : 'en-GB', {
    timeZone: 'UTC',
    year: 'numeric',
    month: 'short',
    day: 'numeric',
  }).format(new Date(ms))
}

export function formatCalendarDateTime(
  isoDateTime: string | null | undefined,
  calendar: CalendarPreference,
  lang: 'en' | 'am' = 'en',
  timeZone = 'Africa/Addis_Ababa',
): string {
  if (!isoDateTime) return '—'
  const dt = new Date(isoDateTime)
  if (Number.isNaN(dt.getTime())) return '—'
  const datePart = formatCalendarDate(isoDateTime.slice(0, 10), calendar, lang)
  const timePart = new Intl.DateTimeFormat(lang === 'am' ? 'am-ET' : 'en-GB', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(dt)
  return `${datePart}, ${timePart}`
}
