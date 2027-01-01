import { describe, expect, it } from 'vitest'
import { advance, BACK, hogToHog, play, RADIUS, RELEASE, restingPlace, score, SIDE, speedFor, thrown, throwStone, trace, worth } from '../src/ice/stones.js'

const stone = (id, side, x, y) => ({ id, side, x, y })
const shot = (more) => ({ broom: 0, speed: speedFor(0), turn: 'in', ...more })

describe('a stone on its own', () => {
  it('takes about 14 seconds from hog line to hog line when it stops on the tee, as on good ice', () => {
    expect(hogToHog(speedFor(0))).toBeCloseTo(14, 0)
    expect(hogToHog(1.5)).toBeNull()
  })

  it.each([-4, -1, 0, 1.2])('stops where the weight says it will: %s m from the tee', (distance) => {
    const end = thrown(play([], shot({ speed: speedFor(distance) })))
    expect(Math.abs(end.x - distance)).toBeLessThan(0.12)
    expect(restingPlace(speedFor(distance))).toBeCloseTo(distance, 9)
  })

  it('bends between one and two metres on a draw, and a mirror image the other way', () => {
    const right = thrown(play([], shot()))
    const left = thrown(play([], shot({ turn: 'out' })))
    expect(right.y).toBeGreaterThan(1)
    expect(right.y).toBeLessThan(2)
    expect(left.y).toBeCloseTo(-right.y, 9)
  })

  it('bends less the harder it is thrown', () => {
    const take = thrown(play([], shot({ speed: 2.9 })))
    expect(take.out).toBe(true) // straight through the rings
    const { points } = trace([], shot({ speed: 2.9 }), undefined, 1)
    const atTee = points.find(([x]) => x >= 0)
    expect(atTee[1]).toBeLessThan(0.7)
  })

  it('goes two or three metres further, and straighter, when swept all the way', () => {
    const plain = thrown(play([], shot({ speed: speedFor(-2.5) })))
    const swept = thrown(play([], shot({ speed: speedFor(-2.5), sweep: 28 })))
    expect(swept.x - plain.x).toBeGreaterThan(2)
    expect(swept.x - plain.x).toBeLessThan(3.5)
    expect(swept.y).toBeLessThan(plain.y)
  })

  it('is taken off if it does not clear the far hog line, goes through the back or touches the side', () => {
    expect(thrown(play([], shot({ speed: 1.8 }))).out).toBe(true)
    expect(thrown(play([], shot({ speed: speedFor(3) }))).out).toBe(true)
    expect(thrown(play([], shot({ broom: 2.2 }))).out).toBe(true)
  })

  it('still counts as in play when it is biting the back line', () => {
    const end = thrown(play([], shot({ speed: speedFor(BACK + RADIUS * 0.6), turn: 'out', broom: 0.8 })))
    expect(end.out).toBe(false)
    expect(end.x).toBeGreaterThan(BACK)
  })
})

describe('stones meeting', () => {
  it('passes nearly all its speed to a stone it hits square on', () => {
    const world = throwStone([stone('y', 'yellow', 0, 0)], shot({ speed: 2.6 }), { curl: 0 })
    while (world.hits.length === 0) advance(world)
    const [hit, own] = world.stones
    expect(hit.vx / (hit.vx + own.vx)).toBeCloseTo(0.95, 2)
    expect(Math.abs(hit.vy)).toBeLessThan(1e-9)
  })

  it('never creates speed, and keeps the total momentum', () => {
    for (let broom = -0.3; broom <= 0.3; broom += 0.05) {
      const world = throwStone([stone('y', 'yellow', 0, 0), stone('r', 'red', 0.4, 0.2)], shot({ speed: 2.8, broom }), { curl: 0, friction: 1e-9 })
      const before = [thrown(world).vx, thrown(world).vy]
      while (world.hits.length === 0 && !world.done && thrown(world).x < 1) advance(world)
      const after = world.stones.reduce(([x, y], s) => [x + s.vx, y + s.vy], [0, 0])
      if (world.stones.some((s) => s.out)) continue
      expect(after[0]).toBeCloseTo(before[0], 6)
      expect(after[1]).toBeCloseTo(before[1], 6)
      const energy = world.stones.reduce((sum, s) => sum + s.vx ** 2 + s.vy ** 2, 0)
      expect(energy).toBeLessThanOrEqual(before[0] ** 2 + before[1] ** 2 + 1e-9)
    }
  })

  it('leaves no two stones overlapping and none outside the sheet, over 300 mixed throws', () => {
    const set = [stone('a', 'yellow', -0.2, 0.1), stone('b', 'red', 0.3, -0.35), stone('c', 'yellow', -2.8, 0.05), stone('d', 'red', 1.1, 0.6)]
    for (let n = 0; n < 300; n++) {
      const world = play(set, { broom: -1.5 + (n % 31) * 0.1, speed: 2 + (n % 17) * 0.08, turn: n % 2 ? 'in' : 'out', sweep: n % 3 ? 0 : 10 })
      const live = world.stones.filter((s) => !s.out)
      for (const s of live) expect(Math.abs(s.y) + RADIUS).toBeLessThanOrEqual(SIDE)
      live.forEach((s, i) => live.slice(i + 1).forEach((t) => expect(Math.hypot(s.x - t.x, s.y - t.y)).toBeGreaterThan(2 * RADIUS - 0.01)))
      expect(world.time).toBeLessThan(40)
    }
  })

  it('does not disturb the stones it was given', () => {
    const set = [stone('y', 'yellow', 0, 0)]
    play(set, shot({ speed: 3 }))
    expect(set).toEqual([stone('y', 'yellow', 0, 0)])
  })

  it('gives the same answer every time, and the drawn line is the line the stone takes', () => {
    const set = [stone('y', 'yellow', 0.2, 0.9)]
    const { points, world } = trace(set, shot())
    expect(points[0]).toEqual([RELEASE, 0])
    expect(points.at(-1)).toEqual([thrown(world).x, thrown(world).y])
    expect(thrown(play(set, shot()))).toEqual(thrown(world))
  })
})

describe('scoring', () => {
  it('counts only the nearest side, and only up to the other side’s best', () => {
    const stones = [stone('r1', 'red', 0.2, 0), stone('r2', 'red', 0, 0.5), stone('y1', 'yellow', 0.9, 0), stone('r3', 'red', 1.5, 0)]
    expect(score(stones)).toEqual({ side: 'red', points: 2, scoring: ['r1', 'r2'] })
    expect(worth(stones, 'yellow')).toBe(-2)
  })

  it('counts a stone that only touches the rings, and nothing outside them', () => {
    expect(worth([stone('r', 'red', 1.829 + RADIUS - 0.001, 0)])).toBe(1)
    expect(worth([stone('r', 'red', 1.829 + RADIUS + 0.001, 0)])).toBe(0)
  })

  it('ignores stones that have been taken off', () => {
    expect(worth([{ ...stone('y', 'yellow', 0, 0), out: true }, stone('r', 'red', 1, 0)])).toBe(1)
  })
})
