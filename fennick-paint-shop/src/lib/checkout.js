// Delivery rules, postcode checks and the checkout form. Nothing here is sent anywhere.

export const FREE_DELIVERY_FROM = 60

const POSTCODE = /^([A-Z]{1,2}\d[A-Z\d]?) ?(\d[A-Z]{2})$/

/** Normalises a UK postcode ("tr19 7aa" → "TR19 7AA") or returns null if it is not one. */
export function normalisePostcode(text) {
  const compact = String(text ?? '').toUpperCase().replace(/\s+/g, '')
  const m = POSTCODE.exec(compact)
  return m ? `${m[1]} ${m[2]}` : null
}

const outward = (postcode) => postcode.split(' ')[0]
const area = (postcode) => /^[A-Z]+/.exec(postcode)[0]
const district = (postcode) => Number(/\d+/.exec(outward(postcode))[0])

/** Crown dependencies are outside UK VAT and our courier contract. */
export const NO_DELIVERY_AREAS = ['GY', 'JE', 'IM']

/** Couriers charge more for the Highlands and Islands, Northern Ireland and the Isles of Scilly. */
export function isRemote(postcode) {
  const a = area(postcode)
  const d = district(postcode)
  if (['HS', 'ZE', 'KW', 'IV', 'BT'].includes(a)) return true
  if (a === 'PH' && d >= 17) return true
  if (a === 'PA' && d >= 20) return true
  if (a === 'KA' && (d === 27 || d === 28)) return true
  if (a === 'TR' && d >= 21 && d <= 25) return true
  return false
}

export const REMOTE_SURCHARGE = 8

export const DELIVERY = {
  letterbox: { label: 'Letterbox post', price: 2.5, note: 'Tester pots only. 2-3 working days by Royal Mail.' },
  standard: { label: 'Standard courier', price: 5.95, note: '3-5 working days. Free on orders of £60 or more.' },
  nextDay: { label: 'Next working day', price: 9.95, note: 'Order by 2pm (UK time), Monday to Friday.' },
}

/** Which delivery options suit a basket. */
export function deliveryOptions(lines) {
  if (!lines.length) return []
  return lines.every((l) => l.finishId === 'tester') ? ['letterbox', 'standard'] : ['standard', 'nextDay']
}

export function deliveryCost(option, subtotal, postcode) {
  const base = DELIVERY[option]
  if (!base) throw new Error(`unknown delivery option ${option}`)
  let price = option === 'standard' && subtotal >= FREE_DELIVERY_FROM ? 0 : base.price
  if (option !== 'letterbox' && postcode && isRemote(postcode)) price += REMOTE_SURCHARGE
  return Math.round(price * 100) / 100
}

/** The UK wall-clock time of an instant, whatever the visitor's own time zone. */
export function londonParts(date) {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', weekday: 'short', hour: 'numeric', minute: 'numeric', year: 'numeric', month: 'numeric', day: 'numeric', hourCycle: 'h23' })
    .formatToParts(date)
    .reduce((acc, p) => ({ ...acc, [p.type]: p.value }), {})
  return { weekday: parts.weekday, hour: Number(parts.hour), minute: Number(parts.minute), date: `${parts.year}-${parts.month.padStart(2, '0')}-${parts.day.padStart(2, '0')}` }
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

/**
 * The date a next-day order arrives: the next working day if ordered before 2pm UK time on a weekday,
 * otherwise the working day after. Bank holidays are not modelled.
 */
export function nextDayArrival(now) {
  const { weekday, hour, date } = londonParts(now)
  const [y, m, d] = date.split('-').map(Number)
  const day = new Date(Date.UTC(y, m - 1, d, 12))
  const working = (dt) => dt.getUTCDay() !== 0 && dt.getUTCDay() !== 6
  let toAdd = WEEKDAYS.indexOf(weekday) >= 1 && WEEKDAYS.indexOf(weekday) <= 5 && hour < 14 ? 1 : 2
  while (toAdd > 0) {
    day.setUTCDate(day.getUTCDate() + 1)
    if (working(day)) toAdd--
  }
  return day.toISOString().slice(0, 10)
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
const PHONE = /^(?:\+44\s?|0)(?:\d\s?){9,10}$/

/** Validates the checkout form. Returns the cleaned order or a message for each problem field. */
export function validateCheckout(form, lines) {
  const errors = {}
  const name = String(form.name ?? '').trim()
  const email = String(form.email ?? '').trim()
  const line1 = String(form.line1 ?? '').trim()
  const town = String(form.town ?? '').trim()
  const phone = String(form.phone ?? '').trim()
  if (!lines.length) errors.basket = 'Your basket is empty'
  if (name.length < 2) errors.name = 'Enter your full name'
  if (!EMAIL.test(email)) errors.email = 'Enter an email address like name@example.com'
  if (phone && !PHONE.test(phone)) errors.phone = 'Enter a UK phone number, like 01736 555 019, or leave it blank'
  if (line1.length < 3) errors.line1 = 'Enter the first line of your address'
  if (town.length < 2) errors.town = 'Enter your town or city'
  const postcode = normalisePostcode(form.postcode)
  if (!postcode) errors.postcode = 'Enter a UK postcode, like TR19 7AA'
  else if (NO_DELIVERY_AREAS.includes(area(postcode))) errors.postcode = 'Sorry, we cannot deliver to the Channel Islands or the Isle of Man'
  const options = deliveryOptions(lines)
  if (!options.includes(form.delivery)) errors.delivery = 'Choose a delivery option'
  if (Object.keys(errors).length) return { ok: false, errors }
  return { ok: true, order: { name, email, phone, line1, town, postcode, delivery: form.delivery } }
}

/** A short, readable order reference, stable for the same basket and time. */
export function orderReference(lines, time) {
  const text = lines.map((l) => `${l.key}x${l.qty}`).join(',') + time
  let h = 2166136261
  for (let i = 0; i < text.length; i++) h = Math.imul(h ^ text.charCodeAt(i), 16777619) >>> 0
  return `FPW-${h.toString(36).toUpperCase().padStart(7, '0').slice(0, 7)}`
}
