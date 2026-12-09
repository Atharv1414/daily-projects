import { hash } from './wall.js'

/** Opening hours. Sessions are two hours; the last one starts two hours before closing. */
export const HOURS = {
  weekday: { open: 10, close: 22 },
  weekend: { open: 9, close: 19 },
}

export const CAPACITY = 60

/** Prices in pence, so sums never pick up floating-point pennies. */
export const PRICES = {
  adult: { peak: 1350, offPeak: 1050, label: 'Adult' },
  concession: { peak: 1150, offPeak: 850, label: 'Student, over-65 or unwaged' },
  junior: { peak: 800, offPeak: 800, label: 'Under 16 (with a climbing adult)' },
}
export const SHOE_HIRE = 400
export const INDUCTION = 600
export const MAX_CLIMBERS = 6

/** Days the centre is closed (Christmas Day and Boxing Day). */
const CLOSED = new Set(['12-25', '12-26'])

/** Today's date in the UK, as YYYY-MM-DD, whatever the visitor's own time zone. */
export function londonToday(now = new Date()) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now)
}

export function londonHour(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).formatToParts(now)
  const get = (t) => Number(parts.find((p) => p.type === t).value)
  return get('hour') + get('minute') / 60
}

export function addDays(iso, days) {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

export const weekday = (iso) => new Date(`${iso}T12:00:00Z`).getUTCDay()
export const isWeekend = (iso) => [0, 6].includes(weekday(iso))
export const isClosed = (iso) => CLOSED.has(iso.slice(5))

export function formatDay(iso, style = 'long') {
  return new Intl.DateTimeFormat('en-GB', { weekday: style, day: 'numeric', month: style === 'long' ? 'long' : 'short', timeZone: 'UTC' }).format(new Date(`${iso}T12:00:00Z`))
}

export const pounds = (pence) => `£${(pence / 100).toFixed(2)}`

const pad = (h) => `${String(h).padStart(2, '0')}:00`

/** Peak is weekday evenings from 17:00 and all weekend. */
export const isPeak = (iso, startHour) => isWeekend(iso) || startHour >= 17

/** Inductions for first-timers run at set times only, when there are staff free on the mats. */
export const hasInduction = (iso, startHour) => (isWeekend(iso) ? [9, 13] : [10, 18]).includes(startHour)

/**
 * Two-hour sessions for a day, with places left. The "already booked" figure is a stand-in for a
 * real booking system: stable for a given date and time, busier at peak.
 */
export function sessionsFor(iso) {
  if (isClosed(iso)) return []
  const { open, close } = isWeekend(iso) ? HOURS.weekend : HOURS.weekday
  const sessions = []
  for (let start = open; start + 2 <= close; start += 2) {
    const peak = isPeak(iso, start)
    const base = peak ? 0.62 : 0.28
    const booked = Math.min(CAPACITY, Math.round(CAPACITY * (base + ((hash(`${iso}-${start}`) % 1000) / 1000) * 0.4)))
    sessions.push({ start: pad(start), end: pad(start + 2), hour: start, peak, induction: hasInduction(iso, start), left: CAPACITY - booked })
  }
  return sessions
}

/** The next seven open days from today. */
export function bookableDays(today) {
  const days = []
  for (let i = 0; days.length < 7 && i < 14; i += 1) {
    const d = addDays(today, i)
    if (!isClosed(d)) days.push(d)
  }
  return days
}

export function quote({ date, hour, adults = 0, concessions = 0, juniors = 0, shoes = 0, firstTimers = 0 }) {
  const band = isPeak(date, hour) ? 'peak' : 'offPeak'
  const lines = [
    { label: PRICES.adult.label, count: adults, each: PRICES.adult[band] },
    { label: PRICES.concession.label, count: concessions, each: PRICES.concession[band] },
    { label: PRICES.junior.label, count: juniors, each: PRICES.junior[band] },
    { label: 'Shoe hire', count: shoes, each: SHOE_HIRE },
    { label: 'Induction for first-timers', count: firstTimers, each: INDUCTION },
  ].filter((l) => l.count > 0)
  return { band, lines, total: lines.reduce((sum, l) => sum + l.count * l.each, 0) }
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

/** Validates a booking. Returns field -> message; empty when the booking can go ahead. */
export function validateBooking(b, today) {
  const errors = {}
  const climbers = (b.adults ?? 0) + (b.concessions ?? 0) + (b.juniors ?? 0)
  const session = b.date ? sessionsFor(b.date).find((s) => s.hour === b.hour) : null
  if (!b.date || !bookableDays(today).includes(b.date)) errors.date = 'Choose a day in the next week.'
  else if (!session) errors.hour = 'Choose a session time.'
  if (climbers === 0) errors.adults = 'Add at least one climber.'
  else if (climbers > MAX_CLIMBERS) errors.adults = `Book up to ${MAX_CLIMBERS} climbers at once. For groups, call us.`
  else if ((b.juniors ?? 0) > 0 && (b.adults ?? 0) + (b.concessions ?? 0) === 0) errors.juniors = 'Under-16s climb with an adult who is also booked in.'
  if (session && climbers > session.left) errors.hour = `Only ${session.left} places left in this session.`
  if ((b.shoes ?? 0) > climbers) errors.shoes = 'Shoe hire cannot be more than the number of climbers.'
  if ((b.firstTimers ?? 0) > climbers) errors.firstTimers = 'First-timers cannot be more than the number of climbers.'
  else if ((b.firstTimers ?? 0) > 0 && session && !session.induction) errors.firstTimers = 'First-timers need a session with an induction. Pick a time marked "induction".'
  if (!b.name?.trim()) errors.name = 'Enter the name the booking is under.'
  if (!b.email?.trim()) errors.email = 'Enter an email address for the confirmation.'
  else if (!EMAIL.test(b.email.trim())) errors.email = 'Enter an email address like name@example.com.'
  if (!b.rules) errors.rules = 'Everyone needs to agree to the wall rules before climbing.'
  return errors
}

/** A short reference a climber can read out at the desk. Derived, so nothing needs to be stored. */
export function bookingReference(b) {
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  let h = hash(`${b.date}|${b.hour}|${b.name}|${b.email}|${b.adults}|${b.concessions}|${b.juniors}`)
  let ref = 'TM-'
  for (let i = 0; i < 6; i += 1) {
    ref += alphabet[h % alphabet.length]
    h = Math.floor(h / alphabet.length) || hash(ref)
  }
  return ref
}

/** Typical occupancy (0 to 1) by hour, from a pretend year of door counts: quiet mornings, busy evenings. */
export function typicalBusyness(iso) {
  const weekend = isWeekend(iso)
  const { open, close } = weekend ? HOURS.weekend : HOURS.weekday
  const rows = []
  for (let h = open; h < close; h += 1) {
    const evening = weekend ? Math.exp(-((h - 14) ** 2) / 10) : Math.exp(-((h - 19) ** 2) / 4)
    const lunch = weekend ? 0 : 0.25 * Math.exp(-((h - 12.5) ** 2) / 1.5)
    rows.push({ hour: h, level: Math.min(1, 0.12 + 0.8 * evening + lunch) })
  }
  return rows
}

/** "Open now until 22:00", "Opens at 09:00" or "Closed today". */
export function openStatus(now = new Date()) {
  const today = londonToday(now)
  if (isClosed(today)) return { open: false, text: 'Closed today' }
  const { open, close } = isWeekend(today) ? HOURS.weekend : HOURS.weekday
  const hour = londonHour(now)
  if (hour < open) return { open: false, text: `Opens today at ${pad(open)}` }
  if (hour < close) return { open: true, text: `Open now until ${pad(close)}` }
  return { open: false, text: 'Closed for tonight' }
}
