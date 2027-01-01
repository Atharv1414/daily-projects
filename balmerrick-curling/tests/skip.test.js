import { describe, expect, it } from 'vitest'
import { BROOMS, callShot, chances, shotMap, SPEEDS, weightName } from '../src/ice/skip.js'
import { situation, SITUATIONS } from '../src/ice/situations.js'
import { iceAfter } from '../src/ice/surface.js'
import { play, RADIUS, speedFor, thrown, worth } from '../src/ice/stones.js'
import { positionWords, resultWords } from '../src/ice/words.js'
import { FIRST_SHOT, readShot, writeShot } from '../src/ice/shot.js'

describe('the six situations', () => {
  it.each(SITUATIONS.map((s) => [s.name, s]))('%s starts unsolved, and the skip finds a shot that works', (_, set) => {
    expect(worth(set.stones)).toBeLessThan(set.want)
    set.stones.forEach((s, i) => set.stones.slice(i + 1).forEach((t) => expect(Math.hypot(s.x - t.x, s.y - t.y)).toBeGreaterThan(2 * RADIUS)))
    const maps = { in: shotMap(set.stones, { turn: 'in' }), out: shotMap(set.stones, { turn: 'out' }) }
    const call = callShot(maps, set.stones, set.want)
    expect(worth(play(set.stones, call).stones)).toBeGreaterThanOrEqual(set.want)
    expect(call.made).toBeGreaterThan(0.1)
    expect(call.made).toBeLessThan(0.97) // a shot nobody can miss is not a puzzle
  })

  it('has one that is much harder than the rest', () => {
    const odds = Object.fromEntries(['last-rock', 'the-double'].map((slug) => {
      const set = situation(slug)
      const maps = { in: shotMap(set.stones, { turn: 'in' }), out: shotMap(set.stones, { turn: 'out' }) }
      return [slug, callShot(maps, set.stones, set.want).made]
    }))
    expect(odds['the-double']).toBeLessThan(odds['last-rock'] / 3)
  })
})

describe('the skip', () => {
  const set = situation('last-rock')
  it('draws a map that matches throwing the shot', () => {
    const map = shotMap(set.stones, { turn: 'out' })
    for (const [b, s] of [[0, 0], [20, 4], [11, 12], [22, 25]]) {
      expect(map[b][s]).toBe(worth(play(set.stones, { broom: BROOMS[b], speed: SPEEDS[s], turn: 'out' }).stones))
    }
  })

  it('calls no shot when there is none', () => {
    const map = shotMap(set.stones, { turn: 'in' })
    expect(callShot({ in: map }, set.stones, 9)).toBeNull()
  })

  it('weighs its chances so that they add up', () => {
    const { made, average } = chances([], { broom: -1.3, speed: speedFor(0), turn: 'in' }, 1)
    expect(made).toBeGreaterThan(0.8)
    expect(made).toBeLessThanOrEqual(1 + 1e-9)
    expect(average).toBeCloseTo(made, 9) // one stone can only score one or nothing
  })

  it('names weights in order', () => {
    expect([-7, -4, -1, 0, 1].map((d) => weightName(speedFor(d)))).toEqual(['Too light', 'Guard', 'Front of the rings', 'Draw to the middle', 'Back of the rings'])
    expect(weightName(3.3)).toBe('Hard take-out')
  })
})

describe('the ice through the day', () => {
  const stops = (hours) => thrown(play([], { broom: -0.6, speed: speedFor(0), turn: 'in' }, iceAfter(hours)))
  it('gets quicker, then slower and straighter', () => {
    expect(stops(3).x).toBeGreaterThan(stops(0).x + 1)
    expect(stops(8).x).toBeLessThan(stops(0).x - 1)
    expect(iceAfter(8).curl).toBeLessThan(iceAfter(0).curl * 0.7)
  })
  it('does not run off the end of the clock', () => expect(iceAfter(99)).toEqual(iceAfter(8)))
})

describe('a shot in the address', () => {
  it('comes back as it went', () => {
    const shot = { broom: -0.85, speed: 2.275, turn: 'out', sweep: 10 }
    expect(readShot(new URLSearchParams(writeShot(shot, { s: 'the-raise' })))).toEqual(shot)
  })
  it.each(['broom=99&speed=-1&turn=up&sweep=3', 'broom=&speed=abc', ''])('ignores nonsense: %s', (text) => {
    expect(readShot(new URLSearchParams(text))).toEqual(FIRST_SHOT)
  })
})

describe('words for what happened', () => {
  it('describes the position without the picture', () => {
    expect(positionWords([{ id: 'y', side: 'yellow', x: -3.83, y: -1.3 }])).toBe('Yellow stone 2.00 m in front of the rings, 1.30 m above the centre line.')
    expect(positionWords([])).toBe('The rings are empty.')
  })
  it('tells a miss from a stone that rolled out after a hit', () => {
    expect(resultWords(play([], { broom: 0, speed: 3.3, turn: 'in' }))).toMatch(/did not stay in play\. Nobody scores/)
    const world = play([{ id: 'y', side: 'yellow', x: 0, y: 0.3 }], { broom: 0, speed: 2.8, turn: 'in' })
    expect(world.hits.length).toBeGreaterThan(0)
    expect(resultWords(world)).toMatch(/knocked out/)
  })
})
