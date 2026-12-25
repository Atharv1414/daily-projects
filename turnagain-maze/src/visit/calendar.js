/* Dates here are plain YYYY-MM-DD strings, compared and added in UTC so that clock changes cannot move a day. */
const CLOSED = new Set(['12-24', '12-25', '12-26', '01-01'])
const BOOK_AHEAD_DAYS = 90

export const isDate = (text) =>
  /^\d{4}-\d{2}-\d{2}$/.test(text ?? '') && toUtc(text).toString() !== 'Invalid Date' && fromUtc(toUtc(text)) === text
const toUtc = (date) => new Date(`${date}T12:00:00Z`)
const fromUtc = (value) => (Number.isNaN(value.getTime()) ? '' : value.toISOString().slice(0, 10))

export function addDays(date, days) {
  const value = toUtc(date)
  value.setUTCDate(value.getUTCDate() + days)
  return fromUtc(value)
}

/** Today in the garden, wherever the visitor's own clock is set. */
export function londonNow(now = new Date()) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(now).map((p) => [p.type, p.value]),
  )
  return { date: `${parts.year}-${parts.month}-${parts.day}`, time: `${parts.hour}:${parts.minute}` }
}

/** Opening times on a date, or null when the garden is closed. */
export function hoursOn(date) {
  const monthDay = date.slice(5)
  if (CLOSED.has(monthDay)) return null
  const summer = monthDay >= '04-01' && monthDay <= '10-31'
  const weekday = toUtc(date).getUTCDay()
  if (!summer && (weekday === 1 || weekday === 2)) return null
  return summer ? { opens: '10:00', lastEntry: '16:00', closes: '17:30' } : { opens: '10:00', lastEntry: '14:00', closes: '15:30' }
}

/** Why a closed day is closed, in words. */
export const closedReason = (date) =>
  CLOSED.has(date.slice(5)) ? 'Closed for the holiday' : 'Closed on winter Mondays and Tuesdays'

/** The next open days, starting with today while people can still get in. */
export function openDays(now, count) {
  const days = []
  let date = now.date
  if (hoursOn(date) && now.time > hoursOn(date).lastEntry) date = addDays(date, 1)
  while (days.length < count) {
    if (hoursOn(date)) days.push(date)
    date = addDays(date, 1)
  }
  return days
}

export const lastBookable = (today) => addDays(today, BOOK_AHEAD_DAYS)

export function bookable(date, now) {
  const hours = hoursOn(date)
  return Boolean(hours) && date >= now.date && date <= lastBookable(now.date) && !(date === now.date && now.time > hours.lastEntry)
}

/** Six or fewer weeks, Monday first; null for the blanks around the month. */
export function monthGrid(month) {
  const first = `${month}-01`
  const blanks = (toUtc(first).getUTCDay() + 6) % 7
  const length = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5)), 0)).getUTCDate()
  const cells = [...Array(blanks).fill(null), ...Array.from({ length }, (_, i) => addDays(first, i))]
  while (cells.length % 7 !== 0) cells.push(null)
  return Array.from({ length: cells.length / 7 }, (_, week) => cells.slice(week * 7, week * 7 + 7))
}

export const monthAfter = (month, by) => {
  const value = toUtc(`${month}-15`)
  value.setUTCMonth(value.getUTCMonth() + by)
  return fromUtc(value).slice(0, 7)
}

const format = (options) => {
  const formatter = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', ...options })
  return (date) => formatter.format(toUtc(date))
}
export const longDate = format({ weekday: 'long', day: 'numeric', month: 'long' })
export const shortDay = format({ weekday: 'short' })
export const dayNumber = format({ day: 'numeric' })
export const dayMonth = format({ day: 'numeric', month: 'short' })
export const monthName = format({ month: 'long', year: 'numeric' })
