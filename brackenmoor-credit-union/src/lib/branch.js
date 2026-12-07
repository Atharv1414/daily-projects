// Branch opening hours, worked out in UK time whatever the visitor's own time zone.

export const HOURS = [
  { day: 'Monday', open: '09:30', close: '16:00' },
  { day: 'Tuesday', open: '09:30', close: '16:00' },
  { day: 'Wednesday', open: '09:30', close: '13:00' },
  { day: 'Thursday', open: '09:30', close: '18:30' },
  { day: 'Friday', open: '09:30', close: '16:00' },
  { day: 'Saturday', open: '10:00', close: '12:30' },
  { day: 'Sunday', open: null, close: null },
]

const ukParts = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/London',
  weekday: 'long',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

/** { day, minutes } in UK local time for an instant. */
export function ukClock(date) {
  const parts = Object.fromEntries(ukParts.formatToParts(date).map((p) => [p.type, p.value]))
  return { day: parts.weekday, minutes: Number(parts.hour) * 60 + Number(parts.minute) }
}

const toMinutes = (hhmm) => {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + m
}

const twelveHour = (hhmm) => {
  const [h, m] = hhmm.split(':').map(Number)
  const suffix = h >= 12 ? 'pm' : 'am'
  const hour = h % 12 === 0 ? 12 : h % 12
  return m === 0 ? `${hour}${suffix}` : `${hour}.${String(m).padStart(2, '0')}${suffix}`
}

/** A short status line such as "Open now until 4pm" or "Closed. Opens Monday 9.30am". */
export function branchStatus(date = new Date()) {
  const { day, minutes } = ukClock(date)
  const index = HOURS.findIndex((h) => h.day === day)
  const today = HOURS[index]
  if (today.open && minutes >= toMinutes(today.open) && minutes < toMinutes(today.close)) {
    return { open: true, text: `Open now until ${twelveHour(today.close)}` }
  }
  if (today.open && minutes < toMinutes(today.open)) {
    return { open: false, text: `Closed. Opens today at ${twelveHour(today.open)}` }
  }
  for (let i = 1; i <= 7; i += 1) {
    const next = HOURS[(index + i) % 7]
    if (next.open) {
      return { open: false, text: `Closed. Opens ${i === 1 ? 'tomorrow' : next.day} at ${twelveHour(next.open)}` }
    }
  }
  return { open: false, text: 'Closed' }
}

export { twelveHour }
