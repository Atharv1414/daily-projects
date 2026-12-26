import { beforeEach, describe, expect, it } from 'vitest'
import contract from '../../contract/contract.json'
import { createDemo } from '../src/lib/demo.js'
import { addDays, clock, daysBetween, daySummary, londonNow, longDate, options } from '../src/lib/diary.js'

describe('free times agree with the API', () => {
  it.each(contract.cases.map((c) => [c.name, c]))('%s', (_name, c) => {
    const choices = options(c.service, c.day, c.taken, { earliest: c.earliest })
    expect(daySummary(choices)).toEqual(c.times)
    const first = choices[0] ? { staff_id: choices[0].staff_id, room_id: choices[0].room_id } : null
    expect(first).toEqual(c.first_choice)
  })
})

describe('dates', () => {
  it('cross months, years and clock changes', () => {
    expect(addDays('2026-12-30', 3)).toBe('2027-01-02')
    expect(addDays('2027-03-27', 2)).toBe('2027-03-29')
    expect(daysBetween('2027-02-20', '2027-03-06')).toBe(14)
    expect(longDate('2027-01-11')).toBe('Monday 11 January')
    expect(clock(53)).toBe('13:15')
  })
  it('use London time in summer and winter', () => {
    expect(londonNow(new Date('2027-06-14T23:30:00Z'))).toEqual({ day: '2027-06-15', minutes: 30 })
    expect(londonNow(new Date('2027-01-14T23:30:00Z'))).toEqual({ day: '2027-01-14', minutes: 1410 })
  })
})

describe('the demo diary', () => {
  let now
  let demo
  const details = { name: 'Ada Finch', email: 'ada@example.com', phone: '07700 900123' }
  const free = async (service, from) =>
    (await demo.availability({ service, from, days: 14 })).flatMap((d) => d.times.map((t) => ({ day: d.day, start: t.start })))

  beforeEach(() => {
    localStorage.clear()
    now = Date.parse('2027-01-08T10:00:00Z')
    demo = createDemo(() => now)
  })

  it('books, moves and cancels', async () => {
    const [first, , , , , later] = await free('check', '2027-01-11')
    const held = await demo.hold({ service: 'check', ...first }, 'one')
    expect(held.status).toBe('held')
    expect(await free('check', '2027-01-11')).not.toContainEqual(first)
    const booked = await demo.confirm(held.ref, held.code, details)
    expect(booked).toMatchObject({ status: 'booked', name: 'Ada Finch', hold_expires_at: null })
    expect(await demo.move(held.ref, held.code, later)).toMatchObject(later)
    expect(await free('check', '2027-01-11')).toContainEqual(first)
    expect(await demo.cancel(held.ref, held.code)).toMatchObject({ status: 'cancelled', name: null })
  })
  it('gives a repeated request the same visit', async () => {
    const [slot] = await free('check', '2027-01-11')
    const first = await demo.hold({ service: 'check', ...slot }, 'same')
    expect((await demo.hold({ service: 'check', ...slot }, 'same')).ref).toBe(first.ref)
  })
  it('lets a hold run out', async () => {
    const [slot] = await free('check', '2027-01-11')
    const held = await demo.hold({ service: 'check', ...slot }, 'one')
    now += 10 * 60_000
    await expect(demo.confirm(held.ref, held.code, details)).rejects.toMatchObject({ code: 'hold_expired' })
    expect(await free('check', '2027-01-11')).toContainEqual(slot)
  })
  it('books a fitting with its follow-up, or neither', async () => {
    const [fitting] = await free('fitting', '2027-01-11')
    const tooSoon = { day: addDays(fitting.day, 13), start: 40 }
    await expect(demo.hold({ service: 'fitting', ...fitting, follow_up: tooSoon }, 'one')).rejects.toThrow('14 to 28 days')
    const person = 1
    const day = (await demo.availability({ service: 'fitting', from: '2027-01-11', days: 14, staffId: person })).find((d) => d.times.length)
    const review = (await demo.availability({ service: 'review', from: addDays(day.day, 14), days: 14, staffId: person })).find((d) => d.times.length)
    const visit = await demo.hold({
      service: 'fitting', day: day.day, start: day.times[0].start, staff_id: person, follow_up: { day: review.day, start: review.times[0].start },
    }, 'two')
    expect(visit.follow_up).toMatchObject({ service: 'review', staff_id: person })
    await expect(demo.move(visit.ref, visit.code, { day: addDays(day.day, 21), start: 36 })).rejects.toMatchObject({ code: 'not_offered' })
  })
  it('keeps no email or phone, and nobody in without the code', async () => {
    const [slot] = await free('check', '2027-01-11')
    const held = await demo.hold({ service: 'check', ...slot }, 'one')
    await demo.confirm(held.ref, held.code, details)
    expect(localStorage.getItem('wrenfield-visits')).not.toMatch(/example\.com|07700/)
    await expect(demo.get(held.ref, 'WRONG')).rejects.toMatchObject({ status: 404 })
  })
  it('starts afresh if its storage is damaged', async () => {
    localStorage.setItem('wrenfield-visits', '{oops')
    expect((await free('check', '2027-01-11')).length).toBeGreaterThan(5)
  })
})
