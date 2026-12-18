import { addDays, CLOSURES, hoursOn, londonParts } from './hours.js'

/** Pre-order slots are every 15 minutes; the kitchen needs 20 minutes' notice for a same-day order. */
export const SLOT_MINUTES = 15
export const PREP_MINUTES = 20
export const DAYS_AHEAD = 7

export const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`

/** Collection times on an Exeter date. On today's date, only times far enough ahead. */
export function slotsOn(date, instant = new Date(), closures = CLOSURES) {
  const hours = hoursOn(date, closures)
  if (!hours) return []
  const now = londonParts(instant)
  if (date < now.date) return []
  const earliest = date === now.date ? Math.max(hours[0], now.minutes + PREP_MINUTES) : hours[0]
  const out = []
  for (let m = Math.ceil(earliest / SLOT_MINUTES) * SLOT_MINUTES; m <= hours[1] - SLOT_MINUTES; m += SLOT_MINUTES) out.push(hhmm(m))
  return out
}

/** The next open days (within a week) that still have collection times. */
export function pickupDays(instant = new Date(), closures = CLOSURES) {
  const today = londonParts(instant).date
  const out = []
  for (let i = 0; i <= DAYS_AHEAD; i += 1) {
    const date = addDays(today, i)
    const slots = slotsOn(date, instant, closures)
    if (slots.length) out.push({ date, slots, today: i === 0 })
  }
  return out
}
