const dateFormat = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })
const shortDate = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const number = new Intl.NumberFormat('en-GB')

export const formatDate = (iso) => dateFormat.format(new Date(`${iso}T00:00:00Z`))
export const formatShortDate = (iso) => shortDate.format(new Date(`${iso}T00:00:00Z`))
export const formatNumber = (n) => number.format(Math.round(n))
export const formatKg = (kg) => `${number.format(Math.round(kg))} kg`
export const formatPercent = (fraction, digits = 1) => `${(fraction * 100).toFixed(digits)}%`

export function coverText(days) {
  if (days === null || days === undefined) return 'not used lately'
  if (days < 1) return 'less than a day left'
  const whole = Math.floor(days)
  return `${whole} day${whole === 1 ? '' : 's'} left`
}

export const STATUS_TEXT = {
  urgent: 'Urgently needed',
  low: 'Running low',
  ok: 'Enough for now',
  plenty: 'Plenty, thank you',
}

/** Height (0-1) of a shelf compartment: four weeks of cover fills it. */
export function shelfFill(days) {
  if (days === null || days === undefined) return 1
  return Math.max(0.04, Math.min(1, days / 28))
}

export function plural(n, word, many = `${word}s`) {
  return `${formatNumber(n)} ${n === 1 ? word : many}`
}
