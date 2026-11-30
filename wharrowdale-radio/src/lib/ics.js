import { DAYS } from './time.js'

const ICS_DAYS = { mon: 'MO', tue: 'TU', wed: 'WE', thu: 'TH', fri: 'FR', sat: 'SA', sun: 'SU' }

/** RFC 5545 text escaping: backslash, semicolon, comma and newlines. */
export function escapeText(text) {
  return String(text).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\r?\n/g, '\\n')
}

/** RFC 5545 folds lines longer than 75 octets, continuing with a single space. Never splits a UTF-8 character. */
export function foldLine(line) {
  const encoder = new TextEncoder()
  const out = []
  let current = ''
  let size = 0
  for (const ch of line) {
    const bytes = encoder.encode(ch).length
    const limit = out.length === 0 ? 75 : 74
    if (size + bytes > limit) {
      out.push(current)
      current = ''
      size = 0
    }
    current += ch
    size += bytes
  }
  out.push(current)
  return out.join('\r\n ')
}

/** The date of the first occurrence of a weekday on or after `from` (a YYYY-MM-DD string). */
export function firstOnOrAfter(from, day) {
  const date = new Date(`${from}T12:00:00Z`)
  const want = (DAYS.indexOf(day) + 1) % 7 // JS: Sunday is 0
  while (date.getUTCDay() !== want) date.setUTCDate(date.getUTCDate() + 1)
  return date.toISOString().slice(0, 10).replace(/-/g, '')
}

function nextDay(yyyymmdd) {
  const date = new Date(`${yyyymmdd.slice(0, 4)}-${yyyymmdd.slice(4, 6)}-${yyyymmdd.slice(6)}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + 1)
  return date.toISOString().slice(0, 10).replace(/-/g, '')
}

/** A calendar file with a weekly repeating event per broadcast, in UK time (TZID=Europe/London). */
export function buildCalendar(broadcasts, { from, stampedAt = '20260101T000000Z', uidDomain = 'wharrowdale-radio.example' }) {
  const lines = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//Wharrowdale Radio//My Week//EN',
    'CALSCALE:GREGORIAN',
    'X-WR-CALNAME:My week on Wharrowdale Radio',
  ]
  for (const b of broadcasts) {
    const date = firstOnOrAfter(from, b.day)
    const [start, end] = b.label.split('–')
    // A show that ends at midnight ends at 00:00 the next day, not 24:00.
    const endDate = end === '00:00' ? nextDay(date) : date
    lines.push(
      'BEGIN:VEVENT',
      `UID:${b.show.slug}-${b.day}-${start.replace(':', '')}@${uidDomain}`,
      `DTSTAMP:${stampedAt}`,
      `DTSTART;TZID=Europe/London:${date}T${start.replace(':', '')}00`,
      `DTEND;TZID=Europe/London:${endDate}T${end.replace(':', '')}00`,
      `RRULE:FREQ=WEEKLY;BYDAY=${ICS_DAYS[b.day]}`,
      `SUMMARY:${escapeText(`${b.show.name} on Wharrowdale Radio 97.1`)}`,
      `DESCRIPTION:${escapeText(`${b.show.presenters.join(' & ')}. ${b.show.blurb}`)}`,
      'END:VEVENT',
    )
  }
  lines.push('END:VCALENDAR')
  return lines.map(foldLine).join('\r\n') + '\r\n'
}
