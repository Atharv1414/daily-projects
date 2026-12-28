/** Dates, prices and the enquiry form. No server: this is a demonstration, and nothing leaves the page. */

const DAY = 86_400_000

/** Dates are plain yyyy-mm-dd strings handled in UTC, so no time zone can shift them by a day. */
export const toDate = (iso) => new Date(`${iso}T00:00:00Z`)
export const toIso = (date) => date.toISOString().slice(0, 10)
export const addDays = (iso, days) => toIso(new Date(toDate(iso).getTime() + days * DAY))

export function today(now = new Date()) {
  // en-CA writes dates the ISO way round.
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London' }).format(now)
}

export const longDate = (iso) =>
  new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(toDate(iso))

export const pounds = (amount) => `£${amount.toLocaleString('en-GB')}`

const HALLS = ['Tarnbeck Village Hall', 'The Drill Hall, Osmery', 'Tarnbeck Village Hall', 'St Oswin’s Rooms, Kelling Bridge']

/** We play a public dance on the second Saturday of each month, except August. */
export function publicDances(from, count = 4) {
  const found = []
  const start = toDate(from)
  for (let m = 0; found.length < count; m++) {
    const first = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + m, 1))
    if (first.getUTCMonth() === 7) continue
    const firstSaturday = 1 + ((6 - first.getUTCDay() + 7) % 7)
    const date = toIso(new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth(), firstSaturday + 7)))
    if (date >= from) found.push({ date, hall: HALLS[first.getUTCMonth() % HALLS.length] })
  }
  return found
}

/** A made-up diary: public dances, plus about half of Saturdays and a few Fridays. */
export function isTaken(iso) {
  const date = toDate(iso)
  if (publicDances(iso, 1)[0].date === iso) return true
  const week = Math.floor(date.getTime() / DAY / 7)
  if (date.getUTCDay() === 6) return week % 9 < 4
  return date.getUTCDay() === 5 && week % 5 === 0
}

/** The closest free dates on the same day of the week, earlier or later. */
export function nearestFree(iso, earliest, count = 3) {
  const free = []
  for (let weeks = 1; free.length < count && weeks < 60; weeks++) {
    for (const candidate of [addDays(iso, -7 * weeks), addDays(iso, 7 * weeks)]) {
      if (candidate >= earliest && !isTaken(candidate) && free.length < count) free.push(candidate)
    }
  }
  return free.sort()
}

export const DISTANCES = {
  near: { label: 'Under 20 miles from Tarnbeck', price: 0 },
  middle: { label: '20 to 60 miles', price: 70 },
  far: { label: '60 to 120 miles', price: 180 },
}

export function quote({ date, minutes, guests, distance }) {
  const day = toDate(date).getUTCDay()
  const weekend = day === 5 || day === 6
  const lines = [{ label: weekend ? 'Four-piece band and caller, Friday or Saturday' : 'Four-piece band and caller', price: weekend ? 820 : 660 }]
  const extra = Math.ceil(Math.max(0, minutes - 120) / 30)
  if (extra > 0) lines.push({ label: `${extra * 30} minutes past two hours`, price: extra * 55 })
  if (guests > 120) lines.push({ label: 'Second pair of speakers for a big room', price: 90 })
  const travel = DISTANCES[distance]
  if (travel?.price) lines.push({ label: `Travel, ${travel.label.toLowerCase()}`, price: travel.price })
  const total = lines.reduce((sum, line) => sum + line.price, 0)
  return { lines, total, deposit: Math.round(total / 4 / 10) * 10 }
}

export const NOTICE_DAYS = 14

/** Errors by field, in the order the fields appear. Each one says how to put it right. */
export function check(form, now = today()) {
  const errors = {}
  const earliest = addDays(now, NOTICE_DAYS)
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.date) || Number.isNaN(toDate(form.date).getTime()) || toIso(toDate(form.date)) !== form.date) {
    errors.date = 'Enter the date of your event.'
  } else if (form.date < earliest) {
    errors.date = `We need two weeks’ notice. The first date we can do is ${longDate(earliest)}.`
  } else if (isTaken(form.date)) {
    errors.date = `We are already playing on ${longDate(form.date)}. Pick another date.`
  }
  if (!form.hall.trim()) errors.hall = 'Enter the name of the hall, or “not booked yet”.'
  if (!Object.hasOwn(DISTANCES, form.distance)) errors.distance = 'Choose how far the hall is from Tarnbeck.'
  if (!form.name.trim()) errors.name = 'Enter your name.'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) errors.email = 'Enter an email address like name@example.com.'
  return errors
}
