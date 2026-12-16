const DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const OPENS = 10
const CLOSES = 16
const isOpenDay = (day) => day >= 2 && day <= 6

/** Open or closed by the clock on the pier, wherever the visitor is. */
export function openState(now) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/London', weekday: 'long', hour: '2-digit', hourCycle: 'h23' })
      .formatToParts(now).map((p) => [p.type, p.value]))
  const day = DAYS.indexOf(parts.weekday)
  const hour = Number(parts.hour)
  if (isOpenDay(day) && hour >= OPENS && hour < CLOSES) return { open: true, text: 'Open now, until 4 pm.' }
  if (isOpenDay(day) && hour < OPENS) return { open: false, text: 'Closed now. We open at 10 am today.' }
  let next = (day + 1) % 7
  let ahead = 1
  while (!isOpenDay(next)) {
    next = (next + 1) % 7
    ahead += 1
  }
  return { open: false, text: `Closed now. We open ${ahead === 1 ? 'tomorrow' : `on ${DAYS[next]}`} at 10 am.` }
}
