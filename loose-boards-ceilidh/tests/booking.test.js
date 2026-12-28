import { describe, expect, it } from 'vitest'
import { addDays, check, isTaken, longDate, nearestFree, publicDances, quote, toDate, today } from '../src/booking/booking.js'

const NOW = '2027-03-01'
const free = nearestFree('2027-05-15', '2027-04-01')[0]
const good = { date: free, hall: 'Drill Hall', distance: 'near', name: 'Sam', email: 'sam@example.com', notes: '' }

describe('dates', () => {
  it('crosses the clock change without losing a day', () => {
    expect(addDays('2027-03-27', 2)).toBe('2027-03-29')
    expect(longDate('2027-03-28')).toMatch(/^Sunday,? 28 March 2027$/)
  })

  it('today is the date in London, not in UTC', () => {
    expect(today(new Date('2027-06-30T23:30:00Z'))).toBe('2027-07-01')
  })

  it('public dances are second Saturdays, and August is off', () => {
    const dances = publicDances('2027-06-01', 4).map((d) => d.date)
    expect(dances).toEqual(['2027-06-12', '2027-07-10', '2027-09-11', '2027-10-09'])
  })

  it('a dance today is still listed, and one yesterday is not', () => {
    expect(publicDances('2027-06-12', 1)[0].date).toBe('2027-06-12')
    expect(publicDances('2027-06-13', 1)[0].date).toBe('2027-07-10')
  })

  it('offers free dates on the same weekday, none too soon', () => {
    const wanted = '2027-06-12'
    const dates = nearestFree(wanted, '2027-06-05')
    expect(dates).toHaveLength(3)
    for (const date of dates) {
      expect(isTaken(date)).toBe(false)
      expect(date >= '2027-06-05').toBe(true)
      expect(toDate(date).getUTCDay()).toBe(6)
    }
  })
})

describe('price', () => {
  const base = { date: '2027-06-16', minutes: 120, guests: 80, distance: 'near' }

  it('is one line for a weekday nearby', () => {
    expect(quote(base)).toMatchObject({ total: 660, deposit: 170, lines: [{ price: 660 }] })
  })

  it('adds the weekend, extra time, a big room and travel', () => {
    const price = quote({ date: '2027-06-19', minutes: 165, guests: 150, distance: 'far' })
    expect(price.lines.map((l) => l.price)).toEqual([820, 110, 90, 180])
    expect(price.total).toBe(1200)
  })
})

describe('the form', () => {
  it('accepts a complete one', () => {
    expect(check(good, NOW)).toEqual({})
  })

  it('lists every problem in the order of the fields', () => {
    expect(Object.keys(check({ date: '', hall: ' ', distance: '', name: '', email: 'x', notes: '' }, NOW))).toEqual([
      'date',
      'hall',
      'distance',
      'name',
      'email',
    ])
  })

  it.each([
    ['2027-02-31', /Enter the date/],
    ['2027-03-10', /two weeks/],
    ['2027-06-12', /already playing/],
  ])('refuses %s', (date, message) => {
    expect(check({ ...good, date }, NOW).date).toMatch(message)
  })
})
