import { addDays, clock, hoursOn, londonParts } from './hours.js'

/** Collection times are every 15 minutes. How much each can take is up to the café. */
export const SLOT_MINUTES = 15

export const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
/** "12:15" -> 735, in minutes after midnight. */
export const toMinutes = (time) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3))

/** "12:15" -> "12.15pm" and "13:00" -> "1pm", the way the café writes its hours. */
export const sayTime = (time) => clock(toMinutes(time))

/** Collection times on an Exeter date. On today's date, only times far enough ahead. */
export function slotsOn(date, instant, { closures, noticeMinutes }) {
  const hours = hoursOn(date, closures)
  const now = londonParts(instant)
  if (!hours || date < now.date) return []
  const earliest = date === now.date ? Math.max(hours[0], now.minutes + noticeMinutes) : hours[0]
  const out = []
  for (let m = Math.ceil(earliest / SLOT_MINUTES) * SLOT_MINUTES; m < hours[1]; m += SLOT_MINUTES) out.push(hhmm(m))
  return out
}

/**
 * The open days that still have collection times, as far ahead as the café allows, each time with
 * how many more bowls it can take. `taken` maps "2026-12-22 12:15" to bowls already ordered.
 */
export function collectionDays(instant, taken, details) {
  const today = londonParts(instant).date
  const out = []
  for (let i = 0; i <= details.daysAhead; i += 1) {
    const date = addDays(today, i)
    const times = slotsOn(date, instant, details).map((time) => ({ time, left: Math.max(0, details.bowlsPerTime - (taken[`${date} ${time}`] ?? 0)) }))
    if (times.length) out.push({ date, times })
  }
  return out
}

/** The first collection time that can take an order of this size, or null. */
export function firstSlot(days, load = 1) {
  for (const { date, times } of days) {
    const t = times.find((x) => x.left >= load)
    if (t) return { date, time: t.time }
  }
  return null
}
