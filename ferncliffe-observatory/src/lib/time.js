// UK civil time helpers. The observatory runs on Europe/London time (GMT in winter, BST in summer).

const TZ = 'Europe/London'

const partsFmt = new Intl.DateTimeFormat('en-GB', {
  timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
})

/** Wall-clock parts of an instant in UK time. */
export function ukParts(date) {
  const p = Object.fromEntries(partsFmt.formatToParts(date).filter((x) => x.type !== 'literal').map((x) => [x.type, Number(x.value)]))
  return { year: p.year, month: p.month, day: p.day, hour: p.hour, minute: p.minute, second: p.second }
}

/** UK offset from UTC in minutes at an instant (0 or 60). */
export function ukOffsetMinutes(date) {
  const p = ukParts(date)
  const asUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second)
  return Math.round((asUtc - Math.floor(date.getTime() / 1000) * 1000) / 60000)
}

/** The instant at which UK clocks show the given wall time. */
export function fromUk(year, month, day, hour = 0, minute = 0) {
  const guess = new Date(Date.UTC(year, month - 1, day, hour, minute))
  const first = new Date(guess.getTime() - ukOffsetMinutes(guess) * 60000)
  return new Date(guess.getTime() - ukOffsetMinutes(first) * 60000)
}

/** "2026-12-14" for the UK calendar date of an instant. */
export function isoDate(date) {
  const p = ukParts(date)
  return `${p.year}-${String(p.month).padStart(2, '0')}-${String(p.day).padStart(2, '0')}`
}

export function parseIsoDate(text) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text || '')
  if (!m) return null
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])]
  const check = new Date(Date.UTC(y, mo - 1, d))
  if (check.getUTCMonth() !== mo - 1 || check.getUTCDate() !== d) return null
  return { year: y, month: mo, day: d }
}

export const addDays = (iso, n) => {
  const p = parseIsoDate(iso)
  const d = new Date(Date.UTC(p.year, p.month - 1, p.day + n))
  return d.toISOString().slice(0, 10)
}

export const formatTime = (date) => new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(date)

export const formatDate = (date, opts = { weekday: 'long', day: 'numeric', month: 'long' }) => new Intl.DateTimeFormat('en-GB', { timeZone: TZ, ...opts }).format(date)

/** Minutes after UK midnight -> "21:30", wrapping past midnight. */
export function minutesLabel(minutes) {
  const m = ((minutes % 1440) + 1440) % 1440
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

/** The instant for an evening date plus minutes after 12:00 (so 0..1080 spans noon to 06:00 next day). */
export function eveningInstant(iso, minutesAfterNoon) {
  const p = parseIsoDate(iso)
  const total = 12 * 60 + minutesAfterNoon
  const day = Math.floor(total / 1440)
  const rest = total % 1440
  const d = new Date(Date.UTC(p.year, p.month - 1, p.day + day))
  return fromUk(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate(), Math.floor(rest / 60), rest % 60)
}
