import { describe, expect, it } from 'vitest'
import { LEVERS } from '../src/box/levers.js'
import { ALL_BACK, blockers, decodeFrame, encodeFrame, flip, frameOf, isFree, isPulled, legal, plan, reachable } from '../src/box/locking.js'

const every = reachable()
const clear = (frame, n) => isPulled(frame, n)

describe('the interlocking, checked in every position it can reach', () => {
  it('reaches every safe position and no other', () => {
    const safe = Array.from({ length: 2 ** LEVERS.length }, (_, frame) => frame).filter(legal)
    expect(every.size).toBe(safe.length)
    expect(safe.every((frame) => every.has(frame))).toBe(true)
  })

  it('never shows clear signals for two trains that could meet', () => {
    const conflicts = [[2, 3], [2, 9], [3, 9], [9, 12]]
    for (const frame of every) for (const [a, b] of conflicts) expect(clear(frame, a) && clear(frame, b)).toBe(false)
  })

  it('never clears a signal over open gates or unlocked points', () => {
    for (const frame of every) {
      if (clear(frame, 2) || clear(frame, 3)) expect([isPulled(frame, 14), isPulled(frame, 5)]).toEqual([true, true])
      if (clear(frame, 11)) expect(isPulled(frame, 14)).toBe(true)
      if (clear(frame, 9)) expect([5, 6, 7, 8].every((n) => isPulled(frame, n))).toBe(true)
      if (clear(frame, 2)) expect(isPulled(frame, 6)).toBe(false)
      if (clear(frame, 3)) expect(isPulled(frame, 6)).toBe(true)
    }
  })

  it('never traps the signalman: any pulled lever can be got back', () => {
    for (const frame of every) {
      if (frame === ALL_BACK) continue
      // Each time one goes back the frame is a step nearer to all back, so this is enough to get home from anywhere.
      expect(LEVERS.some(({ n }) => isPulled(frame, n) && blockers(frame, n).length === 0)).toBe(true)
    }
  })

  it('works the same in both directions: a free move can always be undone', () => {
    for (const frame of every) for (const { n } of LEVERS) if (blockers(frame, n).length === 0) expect(blockers(flip(frame, n), n)).toEqual([])
  })
})

it('gives the same answer from the quick masks as from the full explanation', () => {
  for (let frame = 0; frame < 2 ** LEVERS.length; frame += 1) {
    for (const { n } of LEVERS) if (isFree(frame, n) !== (blockers(frame, n).length === 0)) throw new Error(`lever ${n} in ${frame}`)
  }
})

describe('why a lever will not move', () => {
  it('names every lever in the way and where it must be', () => {
    expect(blockers(frameOf([6]), 2)).toEqual([{ n: 5, mustBe: 'pulled' }, { n: 6, mustBe: 'back' }, { n: 14, mustBe: 'pulled' }])
  })
  it('points at the clear signal when the gates are held', () => {
    expect(blockers(frameOf([5, 14, 2]), 14)).toEqual([{ n: 2, mustBe: 'back' }])
  })
  it('holds points while their lock is in, either way round', () => {
    expect(blockers(frameOf([5]), 6)).toEqual([{ n: 5, mustBe: 'back' }])
    expect(blockers(frameOf([5, 6]), 6)).toEqual([{ n: 5, mustBe: 'back' }])
  })
  it('leaves the spare lever free, always', () => {
    for (const frame of every) expect(blockers(frame, 10)).toEqual([])
  })
})

describe('the plan', () => {
  it('sets the branch road in the only workable order', () => {
    const moves = plan(ALL_BACK, [3])
    expect(moves).toHaveLength(4)
    expect(moves.indexOf(6)).toBeLessThan(moves.indexOf(5))
    expect(moves.at(-1)).toBe(3)
  })
  it('only ever suggests moves the frame allows', () => {
    for (const start of [...every].filter((_, i) => i % 9 === 0)) {
      for (const wanted of [[2, 4, 1], [3], [9, 11], [11, 12, 13]]) {
        let frame = start
        for (const n of plan(start, wanted)) {
          expect(blockers(frame, n)).toEqual([])
          frame = flip(frame, n)
        }
        expect(wanted.every((n) => isPulled(frame, n))).toBe(true)
      }
    }
  })
  it('says so when a train is in the way', () => {
    expect(plan(ALL_BACK, [2], (n) => n === 14)).toBeNull()
  })
})

describe('a frame in the address', () => {
  it('survives the round trip', () => {
    for (const frame of every) expect(decodeFrame(encodeFrame(frame))).toBe(frame)
  })
  it.each(['2', '2-9', '15', 'x', '5-5-99', '-3', null])('refuses %s', (text) => expect(decodeFrame(text)).toBe(ALL_BACK))
})
