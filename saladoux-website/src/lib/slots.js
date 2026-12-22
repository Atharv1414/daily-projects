import { addDays, clock, CLOSURES, hoursOn, londonParts } from './hours.js'

/** Collection times are every 15 minutes, and the kitchen gets 20 minutes' notice. */
export const SLOT_MINUTES = 15
export const PREP_MINUTES = 20
export const DAYS_AHEAD = 7
/** How many bowls the kitchen will take on for each collection time. SAMPLE until the café says. */
export const BOWLS_PER_SLOT = 6

export const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`

/** "12:15" -> "12.15pm" and "13:00" -> "1pm", the way the café writes its hours. */
export function sayTime(time) {
  const [h, m] = time.split(':').map(Number)
  return clock(h * 60 + m)
}

/** Collection times on an Exeter date. On today's date, only times far enough ahead. */
export function slotsOn(date, instant = new Date(), closures = CLOSURES) {
  const hours = hoursOn(date, closures)
  const now = londonParts(instant)
  if (!hours || date < now.date) return []
  const earliest = date === now.date ? Math.max(hours[0], now.minutes + PREP_MINUTES) : hours[0]
  const out = []
  for (let m = Math.ceil(earliest / SLOT_MINUTES) * SLOT_MINUTES; m < hours[1]; m += SLOT_MINUTES) out.push(hhmm(m))
  return out
}

/**
 * The open days in the next week that still have collection times, each time with how many more
 * bowls it can take. `taken` maps "2026-12-22 12:15" to bowls already ordered.
 */
export function collectionDays(instant = new Date(), taken = {}, capacity = BOWLS_PER_SLOT, closures = CLOSURES) {
  const today = londonParts(instant).date
  const out = []
  for (let i = 0; i <= DAYS_AHEAD; i += 1) {
    const date = addDays(today, i)
    const times = slotsOn(date, instant, closures).map((time) => ({ time, left: Math.max(0, capacity - (taken[`${date} ${time}`] ?? 0)) }))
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
