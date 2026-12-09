import { describe, expect, it } from 'vitest'
import { addDays, bookableDays, bookingReference, isPeak, londonHour, londonToday, openStatus, quote, sessionsFor, typicalBusyness, validateBooking } from '../src/lib/booking.js'

const TODAY = '2026-12-09' // a Wednesday
const good = { date: '2026-12-10', hour: 10, adults: 1, concessions: 0, juniors: 0, shoes: 1, firstTimers: 1, name: 'Sam Rowe', email: 'sam@example.com', rules: true }

describe('booking', () => {
  it('works in UK time whatever the visitor’s clock says', () => {
    // 23:30 UTC on 30 June is 00:30 on 1 July in London (BST).
    expect(londonToday(new Date('2026-06-30T23:30:00Z'))).toBe('2026-07-01')
    expect(londonHour(new Date('2026-12-09T18:15:00Z'))).toBeCloseTo(18.25)
  })

  it('lists two-hour sessions within opening hours', () => {
    const weekday = sessionsFor('2026-12-10')
    expect(weekday.map((s) => s.start)).toEqual(['10:00', '12:00', '14:00', '16:00', '18:00', '20:00'])
    const saturday = sessionsFor('2026-12-12')
    expect(saturday[0].start).toBe('09:00')
    expect(saturday.at(-1).end).toBe('19:00')
    expect(saturday.every((s) => s.peak)).toBe(true)
    expect(sessionsFor('2026-12-25')).toEqual([])
    expect(weekday.every((s) => s.left >= 0 && s.left <= 60)).toBe(true)
  })

  it('skips Christmas when offering days', () => {
    const days = bookableDays('2026-12-23')
    expect(days).toHaveLength(7)
    expect(days).not.toContain('2026-12-25')
    expect(days).not.toContain('2026-12-26')
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
  })

  it('prices peak and off-peak in pence', () => {
    expect(isPeak('2026-12-10', 18)).toBe(true)
    expect(isPeak('2026-12-10', 16)).toBe(false)
    const q = quote({ date: '2026-12-10', hour: 18, adults: 2, juniors: 1, shoes: 3, firstTimers: 1 })
    expect(q.total).toBe(2 * 1350 + 800 + 3 * 400 + 600)
    expect(quote({ date: '2026-12-10', hour: 10, adults: 1 }).total).toBe(1050)
  })

  it('accepts a complete booking', () => {
    expect(validateBooking(good, TODAY)).toEqual({})
    expect(bookingReference(good)).toMatch(/^TM-[A-Z2-9]{6}$/)
    expect(bookingReference(good)).toBe(bookingReference({ ...good }))
  })

  it.each([
    [{ name: '' }, 'name'],
    [{ email: 'sam@' }, 'email'],
    [{ rules: false }, 'rules'],
    [{ adults: 0, shoes: 0, firstTimers: 0 }, 'adults'],
    [{ adults: 7 }, 'adults'],
    [{ adults: 0, juniors: 1, shoes: 0, firstTimers: 0 }, 'juniors'],
    [{ shoes: 3 }, 'shoes'],
    [{ hour: 12 }, 'firstTimers'],
    [{ date: '2027-03-01' }, 'date'],
    [{ hour: 11 }, 'hour'],
  ])('rejects %o with an error on %s', (change, field) => {
    expect(validateBooking({ ...good, ...change }, TODAY)).toHaveProperty(field)
  })

  it('describes busyness and opening status', () => {
    const rows = typicalBusyness('2026-12-10')
    expect(rows[0].hour).toBe(10)
    const peak = rows.reduce((a, b) => (b.level > a.level ? b : a))
    expect(peak.hour).toBe(19)
    expect(openStatus(new Date('2026-12-09T12:00:00Z'))).toEqual({ open: true, text: 'Open now until 22:00' })
    expect(openStatus(new Date('2026-12-25T12:00:00Z')).text).toBe('Closed today')
    expect(openStatus(new Date('2026-12-12T07:00:00Z')).text).toBe('Opens today at 09:00')
  })
})
