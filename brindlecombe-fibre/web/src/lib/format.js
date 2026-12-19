export function pounds(pence, { exact = false } = {}) {
  const value = pence / 100
  return value.toLocaleString('en-GB', {
    style: 'currency',
    currency: 'GBP',
    maximumFractionDigits: exact || pence % 100 ? 2 : 0,
    minimumFractionDigits: exact || pence % 100 ? 2 : 0,
  })
}

export function percent(share, digits = 0) {
  return `${(share * 100).toFixed(digits)}%`
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

export function monthName(ym) {
  if (!ym) return 'to be scheduled'
  const [y, m] = ym.split('-').map(Number)
  return `${MONTHS[m - 1]} ${y}`
}

export function shortDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return `${d} ${MONTHS[m - 1].slice(0, 3)}${y === 2026 ? '' : ` ${y}`}`
}

const POSTCODE = /^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})$/

/** Same rule as the API: returns "BC2 4TL" or null. */
export function normalisePostcode(raw) {
  const match = POSTCODE.exec(String(raw).trim().toUpperCase())
  return match ? `${match[1]} ${match[2]}` : null
}

export const STATUS_LABEL = { gathering: 'Gathering pledges', confirmed: 'Build confirmed', live: 'Live now' }
