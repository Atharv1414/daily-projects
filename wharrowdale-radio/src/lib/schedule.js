import { DAYS, MINUTES_PER_DAY, MINUTES_PER_WEEK, parseClock, weekMinute, wrapWeek } from './time.js'

/** Flattens shows into one sorted list of broadcasts, each with start and end as minutes of the week. */
export function buildWeek(shows) {
  const broadcasts = shows.flatMap((show) =>
    show.slots.map((s) => {
      const start = weekMinute(s.day, s.start)
      const length = parseClock(s.end) - parseClock(s.start)
      return { show, day: s.day, start, end: start + length, label: `${s.start}–${s.end === '24:00' ? '00:00' : s.end}` }
    }),
  )
  return broadcasts.sort((a, b) => a.start - b.start)
}

/** Every problem with a week's schedule: gaps, overlaps and slots that run backwards. An empty list means a clean week. */
export function checkWeek(week) {
  const problems = []
  let cursor = 0
  for (const b of week) {
    if (b.end <= b.start) problems.push(`${b.show.name} on ${b.day} ends before it starts`)
    if (b.start > cursor) problems.push(`Dead air before ${b.show.name} on ${b.day}`)
    if (b.start < cursor) problems.push(`${b.show.name} on ${b.day} overlaps the previous show`)
    cursor = Math.max(cursor, b.end)
  }
  if (cursor < MINUTES_PER_WEEK) problems.push('Dead air at the end of Sunday')
  return problems
}

/** The broadcast on air at a minute of the week (binary search; the week is sorted and has no gaps). */
export function onAirAt(week, minute) {
  const m = wrapWeek(minute)
  let lo = 0
  let hi = week.length - 1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (week[mid].end <= m) lo = mid + 1
    else if (week[mid].start > m) hi = mid - 1
    else return week[mid]
  }
  return null
}

/** The next n broadcasts after the one on air, wrapping from Sunday night into Monday. */
export function upNext(week, minute, n = 3) {
  const current = onAirAt(week, minute)
  const index = week.indexOf(current)
  return Array.from({ length: Math.min(n, week.length - 1) }, (_, i) => week[(index + 1 + i) % week.length])
}

export function minutesLeft(broadcast, minute) {
  return broadcast.end - wrapWeek(minute)
}

export function byDay(week) {
  return Object.fromEntries(DAYS.map((d) => [d, week.filter((b) => b.day === d)]))
}

export function filterByGenres(week, genres) {
  if (!genres || genres.length === 0) return week
  const wanted = new Set(genres)
  return week.filter((b) => wanted.has(b.show.genre))
}

/** Speech, local-music and live-hours figures, checked against the licence commitments. */
export function commitments(week, rules) {
  let daytimeTotal = 0
  let daytimeSpeech = 0
  let musicMinutes = 0
  let localMusic = 0
  let liveMinutes = 0
  const byGenre = {}
  for (const b of week) {
    const length = b.end - b.start
    const music = length * (1 - b.show.speech)
    musicMinutes += music
    localMusic += music * b.show.local
    if (b.show.genre !== 'automated') liveMinutes += length
    byGenre[b.show.genre] = (byGenre[b.show.genre] ?? 0) + length
    const dayIndex = DAYS.indexOf(b.day)
    if (dayIndex < 5) {
      const dayStart = dayIndex * MINUTES_PER_DAY
      const overlap = Math.max(0, Math.min(b.end, dayStart + 19 * 60) - Math.max(b.start, dayStart + 6 * 60))
      daytimeTotal += overlap
      daytimeSpeech += overlap * b.show.speech
    }
  }
  const daytimeSpeechShare = daytimeSpeech / daytimeTotal
  const localMusicShare = localMusic / musicMinutes
  const liveHours = liveMinutes / 60
  return {
    daytimeSpeechShare,
    localMusicShare,
    liveHours,
    byGenre,
    checks: [
      { id: 'speech', label: 'Speech on weekday daytimes', value: daytimeSpeechShare, target: rules.daytimeSpeechMin, met: daytimeSpeechShare >= rules.daytimeSpeechMin, unit: 'share' },
      { id: 'local', label: 'Music by valley artists', value: localMusicShare, target: rules.localMusicMin, met: localMusicShare >= rules.localMusicMin, unit: 'share' },
      { id: 'live', label: 'Hours with a presenter in the studio', value: liveHours, target: rules.liveHoursMin, met: liveHours >= rules.liveHoursMin, unit: 'hours' },
    ],
  }
}
