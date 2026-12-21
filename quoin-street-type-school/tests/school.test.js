import { describe, expect, it } from 'vitest'
import { COURSES, checkBooking, filterCourses, isShut, nthWeekday, isoDay, readBookings, saveBooking, sessions, ukToday } from '../src/lib/classes.js'
import { HALF, LETTERS, LOWER, UPPER } from '../src/lib/lay.js'
import { LOOKS_LIKE, ROUNDS, flipDrill, keepBest, layDrill, pick, readBest, verdict } from '../src/lib/practice.js'
import { isToken, supply } from '../src/lib/type.js'

const shelf = (start = {}) => {
  const data = { ...start }
  return { getItem: (k) => data[k] ?? null, setItem: (k, v) => { data[k] = v }, data }
}
const broken = { getItem: () => { throw new Error('no') }, setItem: () => { throw new Error('no') } }

describe('the case', () => {
  it('has a box for everything, and no box crosses the middle', () => {
    expect(LETTERS).toHaveLength(26)
    expect(new Set(UPPER).size).toBe(36)
    for (const b of [...LOWER.map((x) => x.token), ...UPPER]) expect(isToken(b), b).toBe(true)
    for (const b of LOWER) expect(b.column > HALF || b.column + b.columns - 1 <= HALF, b.token).toBe(true)
    expect(LOWER.reduce((n, b) => n + b.rows * b.columns, 0)).toBe(HALF * 2 * 7) // no gaps, no overlaps
  })

  it('gives e the biggest box of any letter, and the most type', () => {
    const size = (t) => { const b = LOWER.find((x) => x.token === t); return b.rows * b.columns }
    for (const l of LETTERS) {
      expect(size('e')).toBeGreaterThanOrEqual(size(l))
      expect(supply('e')).toBeGreaterThanOrEqual(supply(l))
    }
  })
})

describe('practice', () => {
  it('asks ten different letters', () => {
    expect(new Set(layDrill()).size).toBe(ROUNDS)
    expect(pick('ab', 5, () => 0)).toEqual(['a', 'b'])
  })

  it('never asks the same flipped letter twice running', () => {
    for (let n = 0; n < 50; n += 1) {
      const asked = flipDrill()
      expect(asked).toHaveLength(ROUNDS)
      asked.forEach((l, i) => expect(l).not.toBe(asked[i - 1]))
    }
    for (const [a, b] of Object.entries(LOOKS_LIKE)) expect(LOOKS_LIKE[b]).toBe(a)
  })

  it('keeps the best score and survives a broken store', () => {
    const store = shelf()
    expect(keepBest('lay', 6, store).lay).toBe(6)
    expect(keepBest('lay', 4, store).lay).toBe(6)
    expect(readBest(shelf({ 'quoin-street-best': '{bad' }))).toEqual({ lay: 0, flip: 0 })
    expect(keepBest('flip', 9, broken).flip).toBe(9)
    expect(new Set([0, 5, 8, 10].map(verdict)).size).toBe(4)
  })
})

describe('classes', () => {
  it('finds the nth weekday of a month', () => {
    expect(isoDay(nthWeekday(2027, 1, { day: 6, nth: 1 }))).toBe('2027-02-06')
    expect(isoDay(nthWeekday(2026, 10, { day: 0, nth: 3 }))).toBe('2026-11-15')
  })

  it('offers only days to come, never over Christmas', () => {
    for (const course of COURSES) {
      for (const today of ['2026-12-21', '2027-02-28', '2027-06-05']) {
        const found = sessions(course, today)
        expect(found).toHaveLength(3)
        for (const s of found) {
          expect(s.day > today && !isShut(s.day), s.day).toBe(true)
          expect(new Date(`${s.day}T12:00Z`).getUTCDay()).toBe(course.rule.day)
          expect(s.left).toBeGreaterThanOrEqual(0)
          expect(s.left).toBeLessThanOrEqual(course.places)
        }
      }
    }
  })

  it('takes this visitor’s own bookings off what is left', () => {
    const course = COURSES[0]
    const free = sessions(course, '2027-01-10', [], 12).find((s) => s.left >= 2)
    const booked = sessions(course, '2027-01-10', [{ course: course.id, day: free.day, places: 2 }], 12)
    expect(booked.find((s) => s.day === free.day).left).toBe(free.left - 2)
  })

  it('knows what day it is in Britain', () => {
    expect(ukToday(new Date('2026-07-01T23:30:00Z'))).toBe('2026-07-02')
    expect(ukToday(new Date('2026-12-31T23:30:00Z'))).toBe('2026-12-31')
  })

  it('filters by time and experience', () => {
    expect(filterCourses()).toHaveLength(COURSES.length)
    expect(filterCourses('weekday').map((c) => c.id)).toEqual(['hundred-cards'])
    expect(filterCourses('evening', 'set')).toEqual([])
  })

  it('explains what is wrong with a booking', () => {
    const good = { day: '2027-02-06', places: 2, name: 'Ada', email: 'ada@example.co.uk', agree: true }
    expect(checkBooking(good, 4)).toEqual({})
    expect(checkBooking(good, 1).places).toBe('Only one place is left on that date')
    expect(Object.keys(checkBooking({ day: '', places: 0, name: ' ', email: 'ada@', agree: false }, 4))).toEqual(['day', 'places', 'name', 'email', 'agree'])
  })

  it('keeps no name or email', () => {
    const store = shelf()
    expect(saveBooking({ course: 'wood-type', day: '2027-02-21', places: 1, name: 'Ada', email: 'a@b.uk' }, store)).toBe('QS-270221-01')
    expect(JSON.stringify(store.data)).not.toMatch(/Ada|a@b/)
    expect(readBookings(store)).toHaveLength(1)
    expect(readBookings(shelf({ 'quoin-street-bookings': '{"x":1}' }))).toEqual([])
  })
})
