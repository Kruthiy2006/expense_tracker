export const FINANCE_TIME_ZONE = 'Asia/Kolkata'
export const FINANCE_CURRENCY = 'INR'
const locale = 'en-IN'
const currencyFormat = new Intl.NumberFormat(locale, { style: 'currency', currency: FINANCE_CURRENCY })
const numberFormat = new Intl.NumberFormat(locale)
const dateFormat = new Intl.DateTimeFormat(locale, {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: FINANCE_TIME_ZONE,
})
const monthFormat = new Intl.DateTimeFormat(locale, {
  month: 'long', year: 'numeric', timeZone: FINANCE_TIME_ZONE,
})
const monthKeyFormat = new Intl.DateTimeFormat(locale, {
  month: '2-digit', year: 'numeric', timeZone: FINANCE_TIME_ZONE,
})
const todayFormat = new Intl.DateTimeFormat('sv-SE', {
  year: 'numeric', month: '2-digit', day: '2-digit', timeZone: FINANCE_TIME_ZONE,
})
const compactINR = new Intl.NumberFormat(locale, {
  style: 'currency', currency: FINANCE_CURRENCY, notation: 'compact', maximumFractionDigits: 1,
})

export function todayInBengaluru() {
  return todayFormat.format(new Date())
}

export function formatCompactINR(value) {
  return compactINR.format(value)
}

export function formatINR(value) {
  return value == null ? '—' : currencyFormat.format(value)
}

export function formatNumber(value) {
  return value == null ? '—' : numberFormat.format(value)
}

export function formatDate(value) {
  if (value == null) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : dateFormat.format(date)
}

export function isMonthKey(value) {
  return typeof value === 'string' && /^(?!0000)\d{4}-(0[1-9]|1[0-2])$/.test(value)
}

export function formatMonth(month) {
  return isMonthKey(month) ? monthFormat.format(new Date(`${month}-01T00:00:00Z`)) : '—'
}

export function currentMonth(date = new Date()) {
  const parts = monthKeyFormat.formatToParts(date)
  const year = parts.find(({ type }) => type === 'year').value
  const month = parts.find(({ type }) => type === 'month').value
  return `${year}-${month}`
}

export function recentMonths(count, now = new Date()) {
  const date = new Date(`${currentMonth(now)}-01T00:00:00Z`)
  return Array.from({ length: count }, () => {
    const month = currentMonth(date)
    date.setUTCMonth(date.getUTCMonth() - 1)
    return month
  })
}
