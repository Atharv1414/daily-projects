import { describe, expect, test } from 'vitest'
import { MAX_PARTY, SLOT_SPACES, priceFor, problemsWith, readBooking, referenceFor, slotsOn } from '../src/visit/booking.js'
import { addDays, bookable, closedReason, hoursOn, isDate, londonNow, monthAfter, monthGrid, openDays } from '../src/visit/calendar.js'

const NOW = { date: '2026-12-25', time: '09:00' }

describe('opening days', () => {
  test.each([
    ['2026-12-25', null], ['2027-01-01', null], ['2027-01-04', null], ['2027-01-05', null],
    ['2027-01-06', '15:30'], ['2027-03-31', '15:30'], ['2027-04-01', '17:30'], ['2027-07-05', '17:30'], ['2027-10-31', '17:30'], ['2027-11-01', null],
  ])('%s closes at %s', (date, closes) => expect(hoursOn(date)?.closes ?? null).toBe(closes))

  test('closed days say why', () => {
    expect(closedReason('2026-12-25')).toMatch(/holiday/)
    expect(closedReason('2027-01-05')).toMatch(/Mondays and Tuesdays/)
  })

  test('the next open days skip the closed ones', () => {
    expect(openDays(NOW, 3)).toEqual(['2026-12-27', '2026-12-30', '2026-12-31'])
  })

  test('today drops off the list after last entry', () => {
    expect(openDays({ date: '2026-12-27', time: '14:00' }, 1)).toEqual(['2026-12-27'])
    expect(openDays({ date: '2026-12-27', time: '14:01' }, 1)).toEqual(['2026-12-30'])
  })

  test('the garden keeps London time, summer and winter', () => {
    expect(londonNow(new Date('2026-07-01T23:30:00Z'))).toEqual({ date: '2026-07-02', time: '00:30' })
    expect(londonNow(new Date('2026-12-01T23:30:00Z'))).toEqual({ date: '2026-12-01', time: '23:30' })
  })

  test('days are added across a clock change and a leap day', () => {
    expect(addDays('2027-03-27', 2)).toBe('2027-03-29')
    expect(addDays('2028-02-28', 1)).toBe('2028-02-29')
  })

  test.each([['2027-02-30', false], ['27-01-01', false], [null, false], ['2028-02-29', true]])('%s is a date: %s', (text, real) => {
    expect(isDate(text)).toBe(real)
  })

  test('months start on the right weekday', () => {
    const grid = monthGrid('2027-01')
    expect(grid[0]).toEqual([null, null, null, null, '2027-01-01', '2027-01-02', '2027-01-03'])
    expect(grid.flat().filter(Boolean)).toHaveLength(31)
    expect([monthAfter('2026-12', 1), monthAfter('2027-01', -1)]).toEqual(['2027-01', '2026-12'])
  })

  test('booking runs from today to ninety days on', () => {
    expect(bookable('2026-12-23', NOW)).toBe(false)
    expect(bookable('2027-03-25', NOW)).toBe(true)
    expect(bookable('2027-03-26', NOW)).toBe(false)
  })
})

describe('prices', () => {
  test.each([
    [1, 0, 950, 0], [2, 1, 2500, 0], [2, 2, 2800, 300], [2, 3, 2800, 900], [2, 4, 3400, 900], [4, 6, 5600, 1800], [3, 3, 3750, 900], [1, 5, 3950, 0],
  ])('%i adults and %i children cost %ip', (adults, children, total, saved) => {
    expect(priceFor({ adults, children })).toMatchObject({ total, saved })
  })
})

describe('bookings', () => {
  const read = (query) => readBooking(new URLSearchParams(query), NOW)
  const good = { date: '2027-01-02', time: '10:00', adults: 2, children: 0, under4: 0 }

  test('are read from the address', () => {
    expect(read('date=2027-01-02&time=10:00&adults=1&children=2')).toEqual({ date: '2027-01-02', time: '10:00', adults: 1, children: 2, under4: 0 })
  })

  test('drop closed days, times that do not exist and silly numbers', () => {
    expect(read('date=2027-01-01&time=10:00').date).toBeNull()
    expect(read('date=2027-01-02&time=10:07').time).toBeNull()
    expect(read('adults=-4&children=900&under4=x')).toMatchObject({ adults: 2, children: 0, under4: 0 })
    expect(read('adults=99').adults).toBe(MAX_PARTY)
  })

  test('drop a time that is too full for the party', () => {
    const full = slotsOn('2027-01-02', NOW).find((slot) => slot.left > 0 && slot.left < MAX_PARTY)
    expect(read(`date=2027-01-02&time=${full.time}&adults=${full.left}`).time).toBe(full.time)
    expect(read(`date=2027-01-02&time=${full.time}&adults=${full.left + 1}`).time).toBeNull()
  })

  test('slots fit the opening hours and never oversell', () => {
    const slots = slotsOn('2027-01-02', NOW)
    expect([slots[0].time, slots.at(-1).time, slots.length]).toEqual(['10:00', '14:00', 9])
    expect(slots.every((slot) => slot.left >= 0 && slot.left <= SLOT_SPACES)).toBe(true)
    expect(slotsOn('2026-12-27', { date: '2026-12-27', time: '11:10' }).filter((slot) => slot.past)).toHaveLength(3)
    expect(slotsOn('2026-12-25', NOW)).toEqual([])
  })

  test('list every problem at once', () => {
    expect(Object.keys(problemsWith({ ...good, date: null, time: null, adults: 0, children: 1 }, { name: ' ', email: 'me@' }))).toEqual(['date', 'party', 'name', 'email'])
    expect(problemsWith({ ...good, time: null }, { name: 'Ada', email: 'ada@example.com' })).toHaveProperty('time')
    expect(problemsWith({ ...good, children: 11 }, { name: 'Ada', email: 'ada@example.com' })).toHaveProperty('party')
    expect(problemsWith(good, { name: 'Ada', email: 'ada@example.com' })).toEqual({})
  })

  test('get a steady reference', () => {
    expect(referenceFor(good, 'Ada')).toMatch(/^YEW-[A-Z]{5}$/)
    expect(referenceFor(good, 'Ada')).toBe(referenceFor(good, 'Ada'))
    expect(referenceFor(good, 'Ada')).not.toBe(referenceFor(good, 'Bo'))
  })
})
