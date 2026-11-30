// Time on the station clock is "minute of the week": Monday 00:00 is 0, Sunday 23:59 is 10079.

export const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
export const DAY_NAMES = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday', sat: 'Saturday', sun: 'Sunday' }
export const MINUTES_PER_DAY = 24 * 60
export const MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY

/** "19:30" → 1170. "24:00" is allowed as the end of a day. */
export function parseClock(text) {
  const match = /^(\d{2}):(\d{2})$/.exec(text)
  if (!match) throw new Error(`Bad time "${text}"`)
  const [hours, minutes] = [Number(match[1]), Number(match[2])]
  if (minutes > 59 || hours > 24 || (hours === 24 && minutes > 0)) throw new Error(`Bad time "${text}"`)
  return hours * 60 + minutes
}

export function formatClock(minuteOfDay) {
  const m = ((minuteOfDay % MINUTES_PER_DAY) + MINUTES_PER_DAY) % MINUTES_PER_DAY
  return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}

export function weekMinute(day, clock) {
  const index = DAYS.indexOf(day)
  if (index < 0) throw new Error(`Bad day "${day}"`)
  return index * MINUTES_PER_DAY + (typeof clock === 'number' ? clock : parseClock(clock))
}

export function wrapWeek(minute) {
  return ((minute % MINUTES_PER_WEEK) + MINUTES_PER_WEEK) % MINUTES_PER_WEEK
}

export function splitWeekMinute(minute) {
  const m = wrapWeek(minute)
  return { day: DAYS[Math.floor(m / MINUTES_PER_DAY)], minuteOfDay: m % MINUTES_PER_DAY }
}

export function describeWeekMinute(minute) {
  const { day, minuteOfDay } = splitWeekMinute(minute)
  return `${DAY_NAMES[day]} ${formatClock(minuteOfDay)}`
}

/** "thu-1930" ⇄ minute of week, for shareable dial positions in the address bar. */
export function toTuneParam(minute) {
  const { day, minuteOfDay } = splitWeekMinute(minute)
  return `${day}-${formatClock(minuteOfDay).replace(':', '')}`
}

export function fromTuneParam(param) {
  const match = /^(mon|tue|wed|thu|fri|sat|sun)-(\d{2})(\d{2})$/.exec(param ?? '')
  if (!match) return null
  try {
    const clock = parseClock(`${match[2]}:${match[3]}`)
    return clock >= MINUTES_PER_DAY ? null : weekMinute(match[1], clock)
  } catch {
    return null
  }
}

/** The station broadcasts on UK time, whatever the listener's own time zone. */
export function londonWeekMinute(date = new Date()) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
      .formatToParts(date)
      .map((p) => [p.type, p.value]),
  )
  return weekMinute(parts.weekday.slice(0, 3).toLowerCase(), Number(parts.hour) * 60 + Number(parts.minute))
}
