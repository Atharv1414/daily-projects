const DAY = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
const SHORT_DAY = new Intl.DateTimeFormat('en-GB', { weekday: 'short', timeZone: 'UTC' })
const POUNDS = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })

/** Times from the API are clock times at the pier, so no time zone is ever applied to them. */
function asUtc(text) {
  return new Date(`${text.slice(0, 10)}T00:00:00Z`)
}

export const day = (text) => DAY.format(asUtc(text))
export const shortDay = (text) => SHORT_DAY.format(asUtc(text))
export const dayOfMonth = (text) => String(asUtc(text).getUTCDate())
export const clock = (text) => text.slice(11, 16)
export const pounds = (pence) => POUNDS.format(pence / 100)

export function metres(cm) {
  return `${Number((cm / 100).toFixed(2))} m`
}

export function addDays(text, count) {
  const date = asUtc(text)
  date.setUTCDate(date.getUTCDate() + count)
  return date.toISOString().slice(0, 10)
}

export function plural(count, one, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`
}

/** "4.85" or "4,85" to 485. Null when it isn't a sensible number of metres. */
export function parseMetres(text) {
  const match = /^\s*(\d{1,2})(?:[.,](\d{1,2}))?\s*m?\s*$/i.exec(String(text))
  if (!match) return null
  return Number(match[1]) * 100 + Number((match[2] ?? '').padEnd(2, '0'))
}
