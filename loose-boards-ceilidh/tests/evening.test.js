import { describe, expect, it } from 'vitest'
import { DANCES, findDance } from '../src/dance/dances.js'
import { MOODS, advice, optionsOf, readPlan, room, schedule, suggest, writePlan } from '../src/evening/planner.js'

const hall = { width: 10, length: 16 }
const options = { minutes: 120, guests: 70, hall, mood: 'mixed' }

describe('room on the floor', () => {
  it('turns a set round if it fits better that way', () => {
    const kettle = findDance('kettle')
    expect(room(kettle, { width: 7, length: 5 })).toEqual(room(kettle, { width: 5, length: 7 }))
    expect(room(kettle, { width: 5, length: 7 })).toEqual({ sets: 1, people: 8 })
  })

  it('says none when the hall is too small', () => {
    expect(room(findDance('magpie'), { width: 6, length: 6 }).sets).toBe(0)
  })

  it('counts floor, not sets, for a dance round the room', () => {
    expect(room(findDance('lamplighters'), hall)).toEqual({ sets: 1, people: 64 })
    expect(room(findDance('lamplighters'), { width: 4, length: 4 }).sets).toBe(0)
  })
})

describe('schedule', () => {
  it('leaves a gap between dances and none after the last', () => {
    expect(schedule(['lamplighters', 'kettle']).minutes).toBe(9 + 3 + 13)
  })

  it('puts a break after the first half of a long evening', () => {
    const { items } = schedule(['lamplighters', 'kettle', 'lantern', 'rivers', 'plait'])
    expect(items.map((i) => i.kind)).toEqual(['dance', 'dance', 'dance', 'break', 'dance', 'dance'])
    items.slice(1).forEach((item, i) => expect(item.from).toBeGreaterThanOrEqual(items[i].to))
  })

  it('ignores dances that do not exist', () => {
    expect(schedule(['nonsense']).items).toEqual([])
  })
})

describe('suggest', () => {
  it.each(Object.keys(MOODS))('%s: fits the time, starts easy and never repeats a shape', (mood) => {
    for (const minutes of [45, 90, 120, 180]) {
      const ids = suggest({ ...options, minutes, mood })
      expect(ids.length).toBeGreaterThan(1)
      expect(schedule(ids).minutes).toBeLessThanOrEqual(minutes)
      expect(findDance(ids[0]).ease).toBeGreaterThanOrEqual(4)
      ids.slice(1).forEach((id, i) => expect(findDance(id).shape).not.toBe(findDance(ids[i]).shape))
    }
  })

  it('gives the caller nothing to complain about in an ordinary hall', () => {
    expect(advice(suggest(options), options)).toEqual([])
  })

  it('leaves out what does not fit', () => {
    const small = { ...options, guests: 16, hall: { width: 6, length: 7 } }
    for (const id of suggest(small)) expect(room(findDance(id), small.hall).sets).toBeGreaterThan(0)
  })
})

describe('advice', () => {
  const about = (ids, changes = {}) => advice(ids, { ...options, ...changes }).join(' ')

  it('warns about time, space, order and tired legs', () => {
    expect(about(DANCES.map((d) => d.id), { minutes: 60 })).toMatch(/minutes over/)
    expect(about(['lamplighters', 'magpie'], { hall: { width: 6, length: 6 } })).toMatch(/Magpie Threes needs 10\.\d by 10\.\d metres/)
    expect(about(['plait', 'kettle'])).toMatch(/hard one to start with/)
    expect(about(['lamplighters', 'barley', 'plait'])).toMatch(/same shape/)
    expect(about(['magpie', 'plait', 'barley'])).toMatch(/a lot in a row/)
    expect(about(['lamplighters'])).toMatch(/111 minutes left over/)
    expect(about(['lamplighters', 'rivers'], { guests: 200 })).toMatch(/more than two thirds/)
  })

  it('has nothing to say about an empty list', () => {
    expect(advice([], options)).toEqual([])
  })
})

describe('the address', () => {
  it('survives a round trip', () => {
    const plan = { minutes: 90, guests: 44, width: 9, length: 12, mood: 'gentle', ids: ['kettle', 'plait'] }
    expect(readPlan(`?${writePlan(plan)}`)).toEqual(plan)
  })

  it('tells “no list yet” from “an empty list”', () => {
    expect(readPlan('').ids).toBeNull()
    expect(readPlan('?dances=').ids).toEqual([])
  })

  it('puts up with nonsense', () => {
    const plan = readPlan('?minutes=banana&guests=99999&width=-3&mood=toString&dances=kettle.kettle.nope')
    expect(plan).toMatchObject({ minutes: 120, guests: 300, width: 4, mood: 'mixed', ids: ['kettle'] })
    expect(() => suggest(optionsOf(plan))).not.toThrow()
  })
})
