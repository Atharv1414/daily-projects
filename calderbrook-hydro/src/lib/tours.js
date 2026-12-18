import { mulberry32 } from './river.js'

/** Guided walks to the weir and screw house: two a Saturday from March to October 2027, twelve places each. */
export const CAPACITY = 12
export const MAX_GROUP = 6
const TIMES = ['10:30', '14:00']

export function tourSlots(seed = 2027) {
  const rand = mulberry32(seed)
  const slots = []
  const day = new Date(Date.UTC(2027, 2, 6)) // first Saturday in March
  while (day.getUTCMonth() <= 9) {
    for (const time of TIMES) {
      const iso = day.toISOString().slice(0, 10)
      // Spring and late-summer walks are popular; a few are already full.
      const popular = [3, 4, 8].includes(day.getUTCMonth())
      const taken = Math.min(CAPACITY, Math.floor(rand() * (popular ? 15 : 9)))
      slots.push({ id: `${iso}T${time}`, date: iso, time, taken })
    }
    day.setUTCDate(day.getUTCDate() + 7)
  }
  return slots
}

export function placesLeft(slot, extra = 0) {
  return Math.max(0, CAPACITY - slot.taken - extra)
}

export function slotLabel(slot) {
  const d = new Date(`${slot.date}T00:00:00Z`)
  const day = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(d)
  return `${day}, ${slot.time}`
}

export function monthsOf(slots) {
  return [...new Set(slots.map((s) => s.date.slice(0, 7)))]
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

export function validateBooking(form, slot, booked = 0) {
  const errors = {}
  const size = Number(form.size)
  if (!slot) errors.slot = 'Choose a walk.'
  if (!Number.isInteger(size) || size < 1 || size > MAX_GROUP) errors.size = `Groups of 1 to ${MAX_GROUP}. For schools and larger groups, email us instead.`
  else if (slot && size > placesLeft(slot, booked)) errors.size = `Only ${placesLeft(slot, booked)} places left on this walk.`
  if (!form.name?.trim()) errors.name = 'Tell us the lead name for the booking.'
  if (!EMAIL.test(form.email?.trim() ?? '')) errors.email = 'Enter an email address like name@example.co.uk.'
  return errors
}

/** A short, readable reference, stable for the same booking details. */
export function reference(slotId, name, size) {
  let h = 2166136261
  for (const c of `${slotId}|${name.trim().toLowerCase()}|${size}`) h = Math.imul(h ^ c.charCodeAt(0), 16777619)
  return `CB-${(h >>> 0).toString(36).toUpperCase().padStart(6, '0').slice(0, 6)}`
}
