import { describe, expect, it } from 'vitest'
import { COMMITMENTS, SHOWS } from '../src/data/shows.js'
import { WEEK } from '../src/data/station.js'
import { buildCalendar, escapeText, firstOnOrAfter, foldLine } from '../src/lib/ics.js'
import { buildWeek, checkWeek, commitments, filterByGenres, onAirAt, upNext } from '../src/lib/schedule.js'
import { describeWeekMinute, fromTuneParam, londonWeekMinute, parseClock, toTuneParam, weekMinute, wrapWeek } from '../src/lib/time.js'
import { EMPTY_APPLICATION, validateApplication } from '../src/lib/volunteer.js'

describe('station clock', () => {
  it('parses and rejects clock times', () => {
    expect(parseClock('19:30')).toBe(1170)
    expect(parseClock('24:00')).toBe(1440)
    for (const bad of ['7:30', '24:01', '12:60', 'noon']) expect(() => parseClock(bad)).toThrow()
  })

  it('wraps minutes around the week in both directions', () => {
    expect(wrapWeek(-15)).toBe(10080 - 15)
    expect(describeWeekMinute(10080 + 65)).toBe('Monday 01:05')
  })

  it('round-trips the shareable tune parameter and rejects junk', () => {
    const minute = weekMinute('thu', '19:30')
    expect(toTuneParam(minute)).toBe('thu-1930')
    expect(fromTuneParam('thu-1930')).toBe(minute)
    for (const bad of ['thu-2400', 'xyz-1000', 'thu-1975', '', null]) expect(fromTuneParam(bad)).toBeNull()
  })

  it('uses UK time, including British Summer Time', () => {
    expect(londonWeekMinute(new Date('2026-01-05T09:00:00Z'))).toBe(weekMinute('mon', '09:00'))
    expect(londonWeekMinute(new Date('2026-07-06T09:00:00Z'))).toBe(weekMinute('mon', '10:00'))
    expect(londonWeekMinute(new Date('2026-11-29T23:30:00Z'))).toBe(weekMinute('sun', '23:30'))
  })
})

describe('schedule', () => {
  it('has no dead air and no overlaps across the whole week', () => {
    expect(checkWeek(WEEK)).toEqual([])
    expect(WEEK.reduce((sum, b) => sum + b.end - b.start, 0)).toBe(10080)
  })

  it('reports gaps and overlaps when a schedule is broken', () => {
    const broken = buildWeek([
      { slug: 'a', name: 'A', slots: [{ day: 'mon', start: '00:00', end: '10:00' }] },
      { slug: 'b', name: 'B', slots: [{ day: 'mon', start: '09:00', end: '24:00' }] },
    ])
    const problems = checkWeek(broken)
    expect(problems).toContain('B on mon overlaps the previous show')
    expect(problems).toContain('Dead air at the end of Sunday')
  })

  it('every slug is unique and every show is on air at least once', () => {
    expect(new Set(SHOWS.map((s) => s.slug)).size).toBe(SHOWS.length)
    for (const show of SHOWS) expect(WEEK.some((b) => b.show === show)).toBe(true)
  })

  it.each([
    ['mon', '00:00', 'Night Freight'],
    ['tue', '19:00', 'Folk Roots'],
    ['tue', '18:59', 'Wharrowdale Tonight'],
    ['wed', '21:30', 'Awaaz'],
    ['sat', '23:59', 'Basement Tapes'],
    ['sun', '23:59', 'Slow Water'],
  ])('finds the show on air on %s at %s', (day, time, name) => {
    expect(onAirAt(WEEK, weekMinute(day, time)).show.name).toBe(name)
  })

  it('wraps "up next" from Sunday night into Monday morning', () => {
    const next = upNext(WEEK, weekMinute('sun', '22:00'), 2)
    expect(next.map((b) => [b.day, b.show.name])).toEqual([
      ['mon', 'Night Freight'],
      ['mon', 'Mill Gates Breakfast'],
    ])
  })

  it('filters by genre and treats no filter as everything', () => {
    expect(filterByGenres(WEEK, [])).toBe(WEEK)
    const folkAndJazz = filterByGenres(WEEK, ['folk', 'jazz'])
    expect(folkAndJazz.map((b) => b.show.name)).toEqual(['Folk Roots', 'Jazz at the Co-op'])
  })

  it('works out the licence commitments from the schedule', () => {
    const result = commitments(WEEK, COMMITMENTS)
    expect(result.liveHours).toBe(168 - 5 * 6 - 2 * 7)
    expect(result.checks.every((c) => c.met)).toBe(true)
    expect(result.daytimeSpeechShare).toBeGreaterThan(0.3)
    expect(Object.values(result.byGenre).reduce((a, b) => a + b, 0)).toBe(10080)
  })
})

describe('calendar export', () => {
  it('escapes text the way RFC 5545 asks', () => {
    expect(escapeText('Bins; buses, and\nthe bypass \\ etc')).toBe('Bins\\; buses\\, and\\nthe bypass \\\\ etc')
  })

  it('folds long lines at 75 octets without splitting characters', () => {
    const folded = foldLine(`DESCRIPTION:${'é'.repeat(60)}`)
    const encoder = new TextEncoder()
    for (const line of folded.split('\r\n')) expect(encoder.encode(line).length).toBeLessThanOrEqual(75)
    expect(folded.replace(/\r\n /g, '')).toBe(`DESCRIPTION:${'é'.repeat(60)}`)
  })

  it('finds the first matching weekday', () => {
    expect(firstOnOrAfter('2026-11-30', 'mon')).toBe('20261130')
    expect(firstOnOrAfter('2026-11-30', 'sun')).toBe('20261206')
  })

  it('writes weekly events, with midnight endings on the next day', () => {
    const late = WEEK.filter((b) => b.show.slug === 'jazz-at-the-co-op')
    const ics = buildCalendar(late, { from: '2026-11-30' })
    expect(ics.startsWith('BEGIN:VCALENDAR\r\n')).toBe(true)
    expect(ics).toContain('DTSTART;TZID=Europe/London:20261201T210000')
    expect(ics).toContain('DTEND;TZID=Europe/London:20261202T000000')
    expect(ics).toContain('RRULE:FREQ=WEEKLY;BYDAY=TU')
    expect(ics.endsWith('END:VCALENDAR\r\n')).toBe(true)
  })
})

describe('volunteer form', () => {
  const good = {
    ...EMPTY_APPLICATION,
    name: 'Kit Ellison',
    email: 'kit@example.co.uk',
    postcode: 'hx7 8ab',
    dateOfBirth: '2001-03-04',
    roles: ['engineering'],
    availability: ['weekend'],
    consent: true,
  }

  it('accepts a complete application', () => {
    expect(validateApplication(good, '2026-11-30')).toEqual({})
  })

  it('explains every missing answer', () => {
    expect(Object.keys(validateApplication(EMPTY_APPLICATION, '2026-11-30')).sort()).toEqual(
      ['availability', 'consent', 'dateOfBirth', 'email', 'name', 'postcode', 'roles'].sort(),
    )
  })

  it.each([
    ['2010-12-01', /16 or over/],
    ['2010-11-30', null],
    ['1890-01-01', /does not look right/],
  ])('checks age for a date of birth of %s', (dob, message) => {
    const errors = validateApplication({ ...good, dateOfBirth: dob }, '2026-11-30')
    if (message) expect(errors.dateOfBirth).toMatch(message)
    else expect(errors.dateOfBirth).toBeUndefined()
  })

  it('checks UK phone numbers only when one is given', () => {
    expect(validateApplication({ ...good, phone: '01422 555 019' }, '2026-11-30').phone).toBeUndefined()
    expect(validateApplication({ ...good, phone: '+44 7700 900123' }, '2026-11-30').phone).toBeUndefined()
    expect(validateApplication({ ...good, phone: '12345' }, '2026-11-30').phone).toMatch(/UK phone/)
  })
})
