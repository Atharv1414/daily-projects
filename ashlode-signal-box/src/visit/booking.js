/* Dates are plain YYYY-MM-DD strings, worked on in UTC so that clock changes cannot move a day. */
export const TIMES = ['10:30', '12:00', '13:30', '15:00']
export const PLACES = 4
export const PRICE = 18
const CLOSED = new Set(['12-25', '12-26', '01-01'])

const toUtc = (date) => new Date(`${date}T12:00:00Z`)
export const isDate = (text) => /^\d{4}-\d{2}-\d{2}$/.test(text ?? '') && !Number.isNaN(toUtc(text).getTime()) && toUtc(text).toISOString().startsWith(text)

export function today(now = new Date()) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/London', year: 'numeric', month: '2-digit', day: '2-digit' }).format(now)
}

/** Open at weekends. The next `count` running days after today. */
export function openDays(from, count) {
  const days = []
  for (const day = toUtc(from); days.length < count;) {
    day.setUTCDate(day.getUTCDate() + 1)
    const text = day.toISOString().slice(0, 10)
    if ([0, 6].includes(day.getUTCDay()) && !CLOSED.has(text.slice(5))) days.push(text)
  }
  return days
}

export const longDate = (date) => new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(toUtc(date))
export const shortDate = (date) => new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }).format(toUtc(date))

const hash = (text) => [...text].reduce((h, c) => Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0, 2166136261)

/** Places left. There is no server, so other people's bookings are made up from the date, and are the same each time. */
export const placesLeft = (date, time) => Math.max(0, PLACES - (hash(`${date} ${time}`) >>> 8) % 6)

export function problems({ date, time, people, name, email, youngest }, from) {
  const found = {}
  if (!isDate(date) || !openDays(from, 8).includes(date)) found.date = 'Choose one of the days shown.'
  else if (!TIMES.includes(time)) found.time = 'Choose a time.'
  else if (placesLeft(date, time) < Number(people)) {
    const left = placesLeft(date, time)
    found.time = left === 0 ? 'That turn is full. Choose another time.' : `Only ${left} ${left === 1 ? 'place is' : 'places are'} left on that turn. Choose another time or fewer people.`
  }
  if (!name?.trim()) found.name = 'Tell us who to look out for.'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email ?? '')) found.email = 'Enter an email address like jo@example.com.'
  if (!/^\d{1,3}$/.test(String(youngest ?? '').trim())) found.youngest = 'Enter an age in years.'
  else if (Number(youngest) < 10) found.youngest = 'The levers are too heavy for under-tens. They are welcome to watch, free, without a booking.'
  return found
}

export const reference = ({ date, time, email }) => {
  const letters = 'BCDFGHJKLMNPRSTVWXZ'
  let h = hash(`${date}${time}${email.trim().toLowerCase()}`)
  let code = ''
  for (let i = 0; i < 5; i++) {
    code += letters[h % letters.length]
    h = Math.floor(h / letters.length)
  }
  return `ASH-${code}`
}
