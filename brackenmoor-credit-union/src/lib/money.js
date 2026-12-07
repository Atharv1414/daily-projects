const whole = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', maximumFractionDigits: 0 })
const exact = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', minimumFractionDigits: 2 })

/** £1,234.56 from pence. */
export function pounds(pence) {
  return exact.format(pence / 100)
}

/** £1,235 from pence, for headlines. */
export function poundsRounded(pence) {
  return whole.format(Math.round(pence / 100))
}

/** 26.8% from 0.268. */
export function percent(fraction, digits = 1) {
  return `${(fraction * 100).toFixed(digits)}%`
}

/** Parses "£1,250.50", "1250" or "1,250" into pounds. Returns NaN for anything else. */
export function parsePounds(text) {
  const cleaned = String(text ?? '').trim().replace(/^£/, '').replace(/,/g, '')
  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) return Number.NaN
  return Number(cleaned)
}

export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value))
}
