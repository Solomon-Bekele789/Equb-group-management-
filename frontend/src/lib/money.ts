/**
 * Money string formatting helpers (D01 §10).
 * Clients never perform multi-term financial arithmetic with floats; server is authoritative.
 */

const MONEY_RE = /^-?\d+(?:\.\d{1,2})?$/

export function normalizeMoneyInput(raw: string): string {
  return raw.replace(/,/g, '').trim()
}

export function isValidMoneyString(raw: string): boolean {
  const cleaned = normalizeMoneyInput(raw)
  return MONEY_RE.test(cleaned)
}

export function formatMoney(
  value: string | null | undefined,
  currency = 'ETB',
  withCurrency = true,
): string {
  if (value === null || value === undefined || value === '') {
    return withCurrency ? `0.00 ${currency}` : '0.00'
  }
  const cleaned = normalizeMoneyInput(String(value))
  const neg = cleaned.startsWith('-')
  const unsigned = neg ? cleaned.slice(1) : cleaned
  const [intPart = '0', decPart = ''] = unsigned.split('.')
  const formattedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  const paddedDec = decPart.padEnd(2, '0').slice(0, 2)
  const num = `${neg ? '-' : ''}${formattedInt}.${paddedDec}`
  return withCurrency ? `${num} ${currency}` : num
}
