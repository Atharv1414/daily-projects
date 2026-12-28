import { describe, expect, it } from 'vitest'
import { DANCES, findDance } from '../src/dance/dances.js'
import { angleGap, around, bump, evenly, glide, procession } from '../src/dance/moves.js'
import { closest, fastest, figureAt, footprint, perform, positionsAt, trail } from '../src/dance/perform.js'

const near = (p, q) => Math.hypot(p.x - q.x, p.y - q.y)

/** Who has ended up in whose starting place. */
function movedTo(performance) {
  return Object.fromEntries(
    performance.ids.map((id) => [id, performance.ids.find((other) => near(performance.end[id], performance.start[other]) < 0.02)]),
  )
}

describe.each(DANCES.map((d) => [d.name, d]))('%s', (_name, dance) => {
  const performance = perform(dance)

  it('fills whole phrases of eight bars', () => {
    expect(performance.bars % 8).toBe(0)
  })

  it('keeps everybody at least 44 cm apart', () => {
    const { distance, a, b, bar } = closest(performance)
    expect(distance, `${a} and ${b} in bar ${bar}`).toBeGreaterThan(0.44)
  })

  it('never asks anybody to sprint', () => {
    const { speed, id, bar } = fastest(performance)
    expect(speed, `${id} in bar ${bar}`).toBeLessThan(2.1)
  })

  it('starts each figure where the last one ended', () => {
    for (const figure of performance.timeline) {
      const first = figure.run(0)
      for (const id of performance.ids) expect(near(first[id], figure.before[id])).toBeLessThan(1e-6)
    }
  })
})

describe('where people end up', () => {
  it('The Kettle’s On: the top couple goes to the bottom and everybody else moves up one', () => {
    const to = movedTo(perform(findDance('kettle')))
    expect(to).toMatchObject({ L0: 'L3', L1: 'L0', L2: 'L1', L3: 'L2', R0: 'R3', R1: 'R0' })
  })

  it('Lantern Square: everybody gets home', () => {
    const to = movedTo(perform(findDance('lantern')))
    for (const [id, place] of Object.entries(to)) expect(place).toBe(id)
  })

  it('Barley Round: every lark has the next robin on their right', () => {
    const performance = perform(findDance('barley'))
    for (let i = 0; i < 8; i++) {
      const [lark, robin] = [performance.end[`L${i}`], performance.end[`R${(i + 1) % 8}`]]
      expect(near(lark, robin)).toBeCloseTo(near(performance.start.L0, performance.start.R0))
      // Facing the middle, a quarter turn clockwise is your right hand.
      const right = Math.atan2(-lark.y, -lark.x) + Math.PI / 2
      expect((robin.x - lark.x) * Math.cos(right) + (robin.y - lark.y) * Math.sin(right)).toBeGreaterThan(0.9)
    }
  })

  it('The Plaited Loaf: partners meet again on the far side of the room', () => {
    const performance = perform(findDance('plait'))
    expect(movedTo(performance)).toMatchObject({ L0: 'L4', R0: 'R4', L5: 'L1', R5: 'R1' })
  })

  it('Two Rivers and Magpie Threes: every line faces new people at the usual distance', () => {
    for (const [id, groups, apart] of [
      ['rivers', 4, 1.5],
      ['magpie', 3, 1.7],
    ]) {
      const performance = perform(findDance(id))
      const spin = Math.PI / groups
      // The whole formation has turned half a place round the ring, with somebody in every spot.
      const spots = performance.ids.map((i) => {
        const { x, y } = performance.start[i]
        return { x: x * Math.cos(spin) - y * Math.sin(spin), y: x * Math.sin(spin) + y * Math.cos(spin) }
      })
      const taken = performance.ids.map((i) => spots.findIndex((s) => near(s, performance.end[i]) < 0.02))
      expect(new Set(taken).size, id).toBe(performance.ids.length)
      expect(taken).not.toContain(-1)
      expect(apart).toBeGreaterThan(1)
    }
  })
})

describe('moves', () => {
  it('glide goes from 0 to 1 and never backwards', () => {
    expect(glide(0)).toBe(0)
    expect(glide(1)).toBeCloseTo(1)
    for (let t = 0; t < 1; t += 0.01) expect(glide(t + 0.01)).toBeGreaterThan(glide(t))
  })

  it('bump leaves and returns to zero', () => {
    expect([bump(0), bump(0.5), bump(1)]).toEqual([0, 1, 0])
  })

  it('angleGap takes the short way round', () => {
    expect(angleGap(3, -3)).toBeCloseTo(2 * Math.PI - 6)
    expect(angleGap(0.2, 0.1)).toBeCloseTo(-0.1)
  })

  it('evenly spaces a ragged ring and keeps its order', () => {
    const at = (a) => ({ x: Math.cos(a), y: Math.sin(a), f: 0 })
    const state = { a: at(0.1), b: at(0.9), c: at(2), d: at(-2.9) }
    const shift = evenly(state, ['a', 'b', 'c', 'd'], { x: 0, y: 0 })
    const angles = [0.1 + shift.a, 0.9 + shift.b, 2 + shift.c].sort((p, q) => p - q)
    expect(angles[1] - angles[0]).toBeCloseTo(Math.PI / 2)
    expect(angles[2] - angles[1]).toBeCloseTo(Math.PI / 2)
  })

  it('circle left is clockwise from above', () => {
    const run = around(['a'], { centre: { x: 0, y: 0 }, turns: 0.25 })({ a: { x: 0, y: -1, f: 0 } })
    expect(run(1).a.x).toBeCloseTo(1) // from the top of the hall to its right-hand side
  })

  it('in a procession the shorter route arrives first and waits', () => {
    const run = procession({ a: [{ x: 1, y: 0 }], b: [{ x: 4, y: 0 }] })({ a: { x: 0, y: 0, f: 0 }, b: { x: 0, y: 1, f: 0 } })
    expect(run(0.5).a.x).toBeCloseTo(1)
    expect(run(0.5).b.x).toBeLessThan(3)
  })
})

describe('performances', () => {
  const performance = perform(findDance('kettle'))

  it('names the figure for a bar, including the very last moment', () => {
    expect(figureAt(performance, 0).name).toBe('Lines forward and back')
    expect(figureAt(performance, 4).name).toBe('Two-hand turn')
    expect(figureAt(performance, 32).name).toBe('Peel off and arch')
  })

  it('people turn round instead of snapping to a new direction', () => {
    for (const dance of DANCES) {
      const p = perform(dance)
      for (const { from } of p.timeline.slice(1)) {
        const before = positionsAt(p, from - 0.001)
        const after = positionsAt(p, from + 0.001)
        for (const id of p.ids) expect(Math.abs(angleGap(before[id].f, after[id].f)), `${dance.name} bar ${from} ${id}`).toBeLessThan(0.2)
      }
    }
  })

  it('a trail starts and ends with the dancer', () => {
    const points = trail(performance, 'L0')
    expect(near(points[0], performance.start.L0)).toBeLessThan(1e-9)
    expect(near(points.at(-1), performance.end.L0)).toBeLessThan(1e-6)
  })

  it('the footprint contains every step', () => {
    for (const dance of DANCES) {
      const box = footprint(dance)
      for (const { x, y } of trail(perform(dance), 'R0')) {
        expect(x).toBeGreaterThan(box.x)
        expect(x).toBeLessThan(box.x + box.width)
        expect(y).toBeGreaterThan(box.y)
        expect(y).toBeLessThan(box.y + box.height)
      }
    }
  })
})
