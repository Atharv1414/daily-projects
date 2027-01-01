/* Dates are plain YYYY-MM-DD strings, worked on in UTC so that clock changes cannot move a day. */
export const SLOTS = { 3: '19:30', 6: '10:00', 0: '14:00' }
export const PLACES = 16
export const ADULT = 14
export const JUNIOR = 7
export const LARGEST = 8
export const WAYS = [
  ['slide', 'Sliding out', 'The one you have seen on television. You need to be able to crouch.'],
  ['stick', 'Standing, with a stick', 'A pole clips to the handle and you walk the stone forward. No crouching.'],
  ['chair', 'From a wheelchair', 'Ramp to the ice, and a stick. We hold sheet 4, the nearest to the door.'],
]
const MONTHS_OPEN = new Set([9, 10, 11, 0, 1, 2]) // October to March: the ice is melted in spring
const CLOSED = new Set(['12-24', '12-25', '12-26', '12-31', '01-01', '01-02'])

const utc = (date) => new Date(`${date}T12:00:00Z`)

export const today = (now = new Date()) =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now)

const hash = (text) => [...text].reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0, 2166136261)

/** There is no server, so other people's bookings are made up from the date. They are the same on every visit. */
export const placesLeft = (date) => Math.max(0, PLACES - ((hash(date) >>> 7) % 19))

export function sessions(from, count) {
  const found = []
  const day = utc(from)
  for (let tries = 0; found.length < count && tries < 400; tries++) {
    day.setUTCDate(day.getUTCDate() + 1)
    const date = day.toISOString().slice(0, 10)
    const time = SLOTS[day.getUTCDay()]
    if (time && MONTHS_OPEN.has(day.getUTCMonth()) && !CLOSED.has(date.slice(5))) found.push({ date, time, left: placesLeft(date) })
  }
  return found
}

export const longDate = (date) => new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(utc(date))
export const shortDate = (date) => new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }).format(utc(date))

export const price = ({ adults, juniors }) => Number(adults) * ADULT + Number(juniors) * JUNIOR

export function problems({ date, adults, juniors, way, name, email }, from) {
  const found = {}
  const people = Number(adults) + Number(juniors)
  const session = sessions(from, 8).find((s) => s.date === date)
  if (!session) found.date = 'Choose one of the sessions shown.'
  else if (session.left < people) {
    found.date = session.left === 0 ? 'That session is full. Choose another.' : `Only ${session.left} ${session.left === 1 ? 'place is' : 'places are'} left at that session. Choose another, or bring fewer people.`
  }
  if (Number(juniors) > 0 && Number(adults) === 0) found.adults = 'Somebody over 18 has to come with the juniors.'
  else if (people === 0) found.adults = 'Tell us how many people are coming.'
  else if (people > LARGEST) found.adults = `One booking can be for up to ${LARGEST} people. For more, hire a sheet instead.`
  if (!WAYS.some(([id]) => id === way)) found.way = 'Choose how you would like to throw. You can change your mind on the day.'
  if (!name?.trim()) found.name = 'Tell us who to look out for.'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email ?? '')) found.email = 'Enter an email address like jo@example.com.'
  return found
}

export function reference({ date, email }) {
  const letters = 'BCDFGHJKLMNPRSTVWXZ'
  let h = hash(`${date}${email.trim().toLowerCase()}`)
  let code = ''
  for (let i = 0; i < 5; i++) {
    code += letters[h % letters.length]
    h = Math.floor(h / letters.length)
  }
  return `ICE-${code}`
}
