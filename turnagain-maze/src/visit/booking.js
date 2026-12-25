import { randomFrom } from '../maze/random.js'
import { bookable, hoursOn, isDate } from './calendar.js'

export const PRICES = { adult: 950, child: 600, family: 2800 }
export const SLOT_SPACES = 40
export const MAX_PARTY = 12

export const pounds = (pence) => `£${(pence / 100).toFixed(2)}`

/** Half-hour entry times. Spaces taken are made up from the date, so the demo looks lived in but never changes. */
export function slotsOn(date, now) {
  const hours = hoursOn(date)
  if (!hours) return []
  const random = randomFrom(`slots ${date}`)
  const slots = []
  for (let minutes = toMinutes(hours.opens); minutes <= toMinutes(hours.lastEntry); minutes += 30) {
    const time = `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
    const busy = 1 - Math.abs(minutes - 750) / 300
    const taken = Math.min(SLOT_SPACES, Math.round(SLOT_SPACES * busy * (0.35 + random() * 0.85)))
    const past = date === now.date && time < now.time
    slots.push({ time, left: past ? 0 : SLOT_SPACES - taken, past })
  }
  return slots
}

const toMinutes = (time) => Number(time.slice(0, 2)) * 60 + Number(time.slice(3))

/** Cheapest price for a party. A family ticket covers two adults and up to three children. */
export function priceFor({ adults, children }) {
  const plain = (a, c) => a * PRICES.adult + c * PRICES.child
  let best = { families: 0, total: plain(adults, children) }
  for (let families = 1; families * 2 <= adults; families++) {
    const total = families * PRICES.family + plain(adults - families * 2, Math.max(0, children - families * 3))
    if (total < best.total) best = { families, total }
  }
  return { ...best, saved: plain(adults, children) - best.total }
}

const whole = (text, fallback) => (/^\d{1,2}$/.test(text ?? '') ? Math.min(Number(text), MAX_PARTY) : fallback)

/** Reads a booking from the address and drops anything that is not possible, such as a closed day. */
export function readBooking(params, now) {
  const date = isDate(params.get('date')) && bookable(params.get('date'), now) ? params.get('date') : null
  const party = { adults: whole(params.get('adults'), 2), children: whole(params.get('children'), 0), under4: whole(params.get('under4'), 0) }
  const slot = date ? slotsOn(date, now).find((s) => s.time === params.get('time')) : null
  return { date, time: slot && slot.left >= size(party) ? slot.time : null, ...party }
}

export const size = ({ adults, children, under4 }) => adults + children + under4

/** Every problem with a booking, keyed by the field it belongs to. */
export function problemsWith(booking, details) {
  const problems = {}
  if (!booking.date) problems.date = 'Choose a day.'
  else if (!booking.time) problems.time = 'Choose a time to arrive.'
  if (size(booking) > MAX_PARTY) problems.party = `Online bookings are for up to ${MAX_PARTY} people. Ring us for a bigger group.`
  else if (booking.adults === 0) problems.party = 'At least one adult has to come along.'
  if (!details.name.trim()) problems.name = 'Tell us a name for the booking.'
  if (!details.email.trim()) problems.email = 'We need an email address for the ticket.'
  else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(details.email.trim())) problems.email = 'That does not look like an email address. It should be like name@example.com.'
  return problems
}

export function referenceFor(booking, name) {
  const letters = 'ABCDEFGHJKLMNPRSTUVWXYZ'
  const random = randomFrom(`${booking.date} ${booking.time} ${name}`)
  return `YEW-${Array.from({ length: 5 }, () => letters[Math.floor(random() * letters.length)]).join('')}`
}
