import { beforeEach, describe, expect, it } from 'vitest'
import { addBalls, addKit, countItems, empty, FREE_DELIVERY, linePence, MAX_BALLS, read, setBalls, totals } from '../src/lib/basket.js'
import { checkOrder } from '../src/lib/checkout.js'
import { decode, encode, initialState, PRESETS, reduce, START } from '../src/lib/design.js'
import { openState } from '../src/lib/hours.js'
import { resolveMotif } from '../src/lib/motifs.js'
import { buildHash, parseHash } from '../src/lib/router.js'
import { measure, validate } from '../src/lib/swatch.js'

describe('links', () => {
  it('carry a whole design there and back', () => {
    for (const { design } of PRESETS) {
      expect(decode(parseHash(buildHash('/design', encode(design))).query)).toEqual(design)
    }
  })

  it('carry a motif the visitor drew', () => {
    const state = reduce(initialState(START), { type: 'chart', rows: ['#.#', '.#.'] })
    const back = decode(parseHash(buildHash('/design', encode(state.design))).query)
    expect(resolveMotif(back.bands[0].motif).rows).toEqual(['#.#', '.#.'])
  })

  it('still open when part of them is damaged', () => {
    const design = decode({ s: '99', t: '900x1', y: 'tartan', b: 'star-squall-fleece-madder.junk.star-a-b-c' })
    expect(design).toEqual({ ...START, bands: [{ motif: 'star', ground: 'squall', colour: 'fleece', centre: 'madder' }] })
    expect(decode({ b: '' }).bands).toEqual([])
    expect(decode({ b: Array(30).fill('seed-squall-fleece-fleece').join('.') }).bands).toHaveLength(8)
  })
})

describe('editing', () => {
  const start = initialState(START)
  const motifs = (s) => s.design.bands.map((b) => b.motif)

  it('adds, moves and removes bands, keeping the right one selected', () => {
    let s = reduce(start, { type: 'add', motif: 'check' })
    expect([motifs(s).at(-1), s.selected]).toEqual(['check', 5])
    s = reduce(s, { type: 'move', index: 5, by: -1 })
    expect([motifs(s)[4], s.selected]).toEqual(['check', 4])
    expect(reduce(s, { type: 'move', index: 0, by: -1 })).toBe(s)
    s = reduce(s, { type: 'remove', index: 4 })
    expect(motifs(s)).toEqual(motifs(start))
  })

  it('holds eight bands at most', () => {
    let s = start
    for (let i = 0; i < 10; i += 1) s = reduce(s, { type: 'add', motif: 'seed' })
    expect(s.design.bands).toHaveLength(8)
  })

  it('can remove every band and add one again', () => {
    let s = start
    while (s.design.bands.length) s = reduce(s, { type: 'remove', index: 0 })
    expect(s.selected).toBe(-1)
    expect(reduce(s, { type: 'add', motif: 'seed' }).design.bands[0].ground).toBe(START.main)
  })

  it('undoes and redoes, and a dragged stroke is one step', () => {
    let s = reduce(start, { type: 'chart', rows: ['#.'], merge: false })
    s = reduce(s, { type: 'chart', rows: ['##'], merge: true })
    const drawn = s.design
    s = reduce(s, { type: 'undo' })
    expect(s.design).toEqual(START)
    expect(reduce(s, { type: 'undo' })).toBe(s)
    expect(reduce(s, { type: 'redo' }).design).toEqual(drawn)
  })

  it('rejects an action it does not know', () => {
    expect(() => reduce(start, { type: 'felt' })).toThrow('felt')
  })
})

describe('basket', () => {
  beforeEach(empty)

  it('adds balls together and stops at the limit', () => {
    addBalls('haar')
    addBalls('haar', 3)
    expect(read()).toEqual([{ shade: 'haar', balls: 4 }])
    setBalls('haar', 999)
    expect(read()[0].balls).toBe(MAX_BALLS)
    setBalls('haar', 0)
    expect(read()).toEqual([])
  })

  it('holds one kit per design, priced with its pattern', () => {
    const yarn = [{ id: 'squall', balls: 11 }, { id: 'fleece', balls: 1 }]
    addKit('#/design?b=1', 'Mine', yarn)
    addKit('#/design?b=1', 'Mine', yarn)
    expect(countItems(read())).toBe(1)
    expect(linePence(read()[0])).toBe(12 * 420 + 650)
  })

  it('charges postage only under the free limit', () => {
    const balls = (n) => [{ shade: 'haar', balls: n }]
    expect(totals(balls(14))).toEqual({ goods: 5880, post: 395, total: 6275 })
    expect(totals(balls(15)).post).toBe(0)
    expect(totals(balls(15)).goods).toBeGreaterThanOrEqual(FREE_DELIVERY)
    expect(totals(balls(1), 'collect').post).toBe(0)
    expect(totals([]).total).toBe(0)
  })

  it('ignores anything in storage that is not a basket', () => {
    localStorage.setItem('skerravoe-basket', '{oops')
    expect(read()).toEqual([])
    localStorage.setItem('skerravoe-basket', JSON.stringify([{ shade: 'tartan', balls: 1 }, { shade: 'haar', balls: -2 }, null, { shade: 'peat', balls: 2 }]))
    expect(read()).toEqual([{ shade: 'peat', balls: 2 }])
  })
})

describe('order form', () => {
  const good = { name: 'Ada', email: 'ada@example.com', delivery: 'post', postcode: 'ze1 0aa' }

  it('accepts a good order and lists every problem with a bad one', () => {
    expect(checkOrder(good)).toEqual([])
    expect(checkOrder({ name: ' ', email: 'ada@', delivery: 'post', postcode: '123' }).map((e) => e.field)).toEqual(['name', 'email', 'postcode'])
    expect(checkOrder({ ...good, delivery: 'collect', postcode: '' })).toEqual([])
  })
})

describe('swatch', () => {
  it('turns a count into a chest size', () => {
    const r = measure({ stitches: 54, rounds: 66, across: 20, wanted: 26, sizeId: 4 })
    expect(r.per10).toBe(27)
    expect(r.actual).toBeCloseTo(100.1, 1)
    expect([r.tension, r.usable]).toEqual(['27x33', true])
    expect(r.advice).toContain('0.25 mm bigger')
    expect(measure({ stitches: 24, rounds: 30, across: 10, wanted: 26, sizeId: 4 }).advice).toContain('smaller')
    expect(measure({ stitches: 26, rounds: 32, across: 10, wanted: 26, sizeId: 4 }).advice).toContain('Cast on')
    expect(measure({ stitches: 50, rounds: 30, across: 10, wanted: 26, sizeId: 4 }).usable).toBe(false)
  })

  it('asks for numbers it can use', () => {
    expect(validate({ across: '10', stitches: '27', rounds: '33' })).toEqual({})
    expect(Object.keys(validate({ across: '0', stitches: 'lots', rounds: '' }))).toEqual(['across', 'stitches', 'rounds'])
  })
})

describe('opening hours', () => {
  it.each([
    ['2026-12-16T12:00:00Z', true, 'until 4 pm'],
    ['2026-12-16T16:00:00Z', false, 'tomorrow'],
    ['2026-12-19T18:00:00Z', false, 'on Tuesday'],
    ['2026-12-21T12:00:00Z', false, 'tomorrow'],
    ['2026-12-16T08:00:00Z', false, 'today'],
    ['2026-07-15T09:30:00Z', true, 'until 4 pm'], // 10:30 in British Summer Time
  ])('%s', (at, open, words) => {
    const state = openState(new Date(at))
    expect(state.open).toBe(open)
    expect(state.text).toContain(words)
  })
})
