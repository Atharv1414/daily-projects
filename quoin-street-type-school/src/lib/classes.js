/* The timetable is worked out from rules ("first Saturday of the month"), so the site never shows dates gone by. */

export const COURSES = [
  { id: 'first-forme', name: 'First Forme', when: 'weekend', level: 'new', price: 95, places: 8, rule: { day: 6, nth: 1 }, time: '10am to 4.30pm', line: 'Your name, your words, your print, in one day.', text: 'You learn the lay of the case, set four lines by hand, lock them up and pull twenty copies on an Adana 8 × 5. Lunch is soup.', bring: 'Up to 30 words you would like to see in print.' },
  { id: 'tuesday-comps', name: 'Tuesday Comps', when: 'evening', level: 'new', price: 165, places: 6, rule: { day: 2, nth: 2 }, time: '6.30pm to 9pm, for six weeks', line: 'Slow evenings, one small book.', text: 'Six Tuesdays. Each person sets one page, and by the last week there is a sewn eight-page pamphlet with everybody in it.', bring: 'Some patience, and a jumper. The shop is cold in the evening.' },
  { id: 'wood-type', name: 'Wood Type Posters', when: 'weekend', level: 'new', price: 110, places: 8, rule: { day: 0, nth: 3 }, time: '10am to 4pm', line: 'Big letters, bad kerning, great fun.', text: 'Forty founts of Victorian wood type and a proofing press the size of a door. You go home with ten posters, still a bit damp.', bring: 'A short sentence you would happily shout.' },
  { id: 'two-colours', name: 'Two Colours, One Press', when: 'weekend', level: 'set', price: 120, places: 5, rule: { day: 6, nth: 3 }, time: '10am to 5pm', line: 'Registration, overprinting and swearing.', text: 'Split a design into two formes, line up the second colour within half a point, and find out what happens where the inks cross.', bring: 'A design in two colours, or an idea for one.' },
  { id: 'hundred-cards', name: 'A Hundred Cards', when: 'weekday', level: 'set', price: 130, places: 5, rule: { day: 4, nth: 2 }, time: '9.30am to 4pm', line: 'One card, a hundred times, all the same.', text: 'Make-ready is the difference between one good print and a hundred. A quiet Thursday spent on packing, inking and feeding.', bring: 'Wording for a calling card or an invitation.' },
  { id: 'family-morning', name: 'Family Morning', when: 'weekend', level: 'new', price: 38, places: 6, per: 'pair', rule: { day: 6, nth: 4 }, time: '10am to 12.30pm', line: 'One adult, one child of seven or over.', text: 'Rubber-roller printing with large wood letters. Every child leaves with a door sign and clean-ish hands.', bring: 'Clothes that have seen worse.' },
]
export const WHEN = { all: 'Any time', weekend: 'Weekends', weekday: 'Weekdays', evening: 'Evenings' }
export const LEVELS = { all: 'Everyone', new: 'Never set type', set: 'Have set type' }

/** The school shuts over Christmas and New Year. */
export const isShut = (day) => day.slice(5) >= '12-22' || day.slice(5) <= '01-03'

const pad = (n) => String(n).padStart(2, '0')
export const isoDay = (date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`

/** Today in the school's town, wherever the visitor is. */
export function ukToday(now = new Date()) {
  const [d, m, y] = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London' }).format(now).split('/')
  return `${y}-${m}-${d}`
}

export function nthWeekday(year, month, { day, nth }) {
  const first = new Date(year, month, 1).getDay()
  return new Date(year, month, 1 + ((day - first + 7) % 7) + (nth - 1) * 7)
}

/** A steady pretend number of places already sold, so that the page looks lived in and never flickers. */
function sold(course, day) {
  let hash = 7
  for (const c of course.id + day) hash = (hash * 31 + c.charCodeAt(0)) % 9973
  return hash % (course.places + 2)
}

/** The next few dates after today, with places left. Bookings made in this browser are taken off. */
export function sessions(course, today, bookings = [], count = 3) {
  const [year, month] = today.split('-').map(Number)
  const found = []
  for (let i = 0; found.length < count; i += 1) {
    const day = isoDay(nthWeekday(year, month - 1 + i, course.rule))
    if (day <= today || isShut(day)) continue
    const mine = bookings.filter((b) => b.course === course.id && b.day === day).reduce((sum, b) => sum + b.places, 0)
    found.push({ day, left: Math.max(0, course.places - sold(course, day) - mine) })
  }
  return found
}

export const filterCourses = (when = 'all', level = 'all') => COURSES.filter((c) => (when === 'all' || c.when === when) && (level === 'all' || c.level === level))

export const longDay = (day) => new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`))
export const shortDay = (day) => new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(`${day}T12:00:00Z`))

export function checkBooking({ day, places, name, email, agree }, available) {
  const errors = {}
  if (!day) errors.day = 'Choose a date'
  if (!(places >= 1)) errors.places = 'Choose how many places'
  else if (places > available) errors.places = available === 1 ? 'Only one place is left on that date' : `Only ${available} places are left on that date`
  if (name.trim().length < 2) errors.name = 'Enter your name'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(email.trim())) errors.email = 'Enter an email address, like ada@example.co.uk'
  if (!agree) errors.agree = 'Tick to say you will wear closed shoes'
  return errors
}

const KEY = 'quoin-street-bookings'
export function readBookings(store = globalThis.localStorage) {
  try {
    const list = JSON.parse(store.getItem(KEY))
    return Array.isArray(list) ? list.filter((b) => b && typeof b.course === 'string' && Number.isInteger(b.places)) : []
  } catch {
    return []
  }
}
export function saveBooking({ course, day, places }, store = globalThis.localStorage) {
  const list = [...readBookings(store), { course, day, places }]
  try {
    store.setItem(KEY, JSON.stringify(list)) // no name or email is ever kept
  } catch { /* private browsing */ }
  return `QS-${day.slice(2).replaceAll('-', '')}-${String(list.length).padStart(2, '0')}`
}
