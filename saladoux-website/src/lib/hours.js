/**
 * Opening hours, worked out in Exeter time whatever the visitor's own time zone is.
 * Times are minutes after midnight. Monday is 1, Sunday is 7 (ISO weekdays).
 */

// CONFIRMED by the Instagram bio: "Open Tuesday - Saturday 11am - 3pm".
export const WEEK = {
  1: null,
  2: [660, 900],
  3: [660, 900],
  4: [660, 900],
  5: [660, 900],
  6: [660, 900],
  7: null,
}

export const DAY_NAMES = ['', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

/** Whole days the studio is shut, inclusive ranges of Exeter dates. */
// SAMPLE: the usual bank-holiday closures, until the café confirms its own.
export const CLOSURES = [
  { from: '2026-12-25', to: '2026-12-26', reason: 'Christmas Day and Boxing Day' },
  { from: '2027-01-01', to: '2027-01-01', reason: "New Year's Day" },
]

const fmt = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/London',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  weekday: 'short',
  hourCycle: 'h23',
})
const ISO_DAY = { Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6, Sun: 7 }

/** The Exeter calendar date, ISO weekday and minute of the day for an instant. */
export function londonParts(instant) {
  const p = Object.fromEntries(fmt.formatToParts(instant).map((x) => [x.type, x.value]))
  return { date: `${p.year}-${p.month}-${p.day}`, weekday: ISO_DAY[p.weekday], minutes: Number(p.hour) * 60 + Number(p.minute) }
}

export function closureOn(date, closures = CLOSURES) {
  return closures.find((c) => date >= c.from && date <= c.to) ?? null
}

/** Opening hours for an Exeter date string, or null when shut all day. */
export function hoursOn(date, closures = CLOSURES) {
  if (closureOn(date, closures)) return null
  const [y, m, d] = date.split('-').map(Number)
  const weekday = ((new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7) + 1
  return WEEK[weekday]
}

export function clock(minutes) {
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  const suffix = h >= 12 ? 'pm' : 'am'
  const h12 = h % 12 === 0 ? 12 : h % 12
  return m === 0 ? `${h12}${suffix}` : `${h12}.${String(m).padStart(2, '0')}${suffix}`
}

export function addDays(date, n) {
  const [y, m, d] = date.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d + n)).toISOString().slice(0, 10)
}

/**
 * Is the studio open at this instant, and what happens next?
 * Returns { open, label } where label is a short sentence such as "Open until 5pm".
 */
export function status(instant = new Date(), closures = CLOSURES) {
  const { date, minutes } = londonParts(instant)
  const today = hoursOn(date, closures)
  if (today && minutes >= today[0] && minutes < today[1]) {
    const closingSoon = today[1] - minutes <= 30
    return { open: true, label: `${closingSoon ? 'Closing soon: open' : 'Open'} until ${clock(today[1])}` }
  }
  if (today && minutes < today[0]) return { open: false, label: `Closed. Opens today at ${clock(today[0])}` }
  for (let i = 1; i <= 21; i += 1) {
    const next = addDays(date, i)
    const h = hoursOn(next, closures)
    if (h) {
      const [y, m, d] = next.split('-').map(Number)
      const when = i === 1 ? 'tomorrow' : new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
      return { open: false, label: `Closed. Opens ${when} at ${clock(h[0])}` }
    }
  }
  return { open: false, label: 'Closed' }
}
