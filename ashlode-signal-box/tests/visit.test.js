import { describe, expect, it } from 'vitest'
import { beats, CODES, readTaps, schedule } from '../src/box/bells.js'
import { isDate, openDays, placesLeft, problems, reference, TIMES, today } from '../src/visit/booking.js'

describe('bells', () => {
  it.each(CODES.map((c) => c.code))('reads back what it plays: %s', (code) => {
    expect(readTaps(schedule(code))).toBe(code)
    expect(schedule(code)).toHaveLength(beats(code))
  })
  it('hears nothing in silence', () => expect(readTaps([])).toBe(''))
})

describe('booking', () => {
  const from = '2026-12-30'
  const [date] = openDays(from, 1)
  const time = TIMES.find((t) => placesLeft(date, t) >= 2)
  const good = { date, time, people: 2, name: 'Ada', email: 'ada@example.com', youngest: '11' }

  it('opens at weekends, but not on Christmas Day or New Year', () => {
    expect(openDays('2026-12-24', 3)).toEqual(['2026-12-27', '2027-01-02', '2027-01-03'])
    expect(openDays('2022-12-23', 2)).toEqual(['2022-12-24', '2022-12-31']) // the 25th was a Sunday, and so was 1 January
  })
  it('uses the date in Britain', () => expect(today(new Date('2026-07-01T23:30:00Z'))).toBe('2026-07-02'))
  it('knows a real date', () => expect(['2026-02-29', '2026-2-1', '2028-02-29'].map(isDate)).toEqual([false, false, true]))
  it('accepts a good booking', () => expect(problems(good, from)).toEqual({}))
  it.each([
    [{ date: '2027-01-04' }, 'date'], [{ time: '' }, 'time'], [{ people: 9 }, 'time'], [{ name: ' ' }, 'name'],
    [{ email: 'ada@' }, 'email'], [{ youngest: '9' }, 'youngest'], [{ youngest: 'ten' }, 'youngest'],
  ])('explains what is wrong with %o', (change, field) => expect(Object.keys(problems({ ...good, ...change }, from))).toEqual([field]))
  it('gives the same reference for the same booking', () => {
    expect(reference(good)).toMatch(/^ASH-[A-Z]{5}$/)
    expect(reference({ ...good, email: 'ADA@example.com ' })).toBe(reference(good))
  })
})
