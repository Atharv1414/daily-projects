import { describe, expect, it } from 'vitest'
import { bench, holds, start } from '../src/lib/bench.js'
import { emptyLines, readJob, readLines, setName, writeJob, writeLines } from '../src/lib/forme.js'
import { centre, fill, rangeLeft, spread, trim, widestGap } from '../src/lib/justify.js'
import { EM, MEASURE, SPACES, STEP, TOTAL_SORTS, fromText, isSort, left, lineWidth, points, readLine, refusal, slackOf, supply, widthOf } from '../src/lib/type.js'
import WIDTHS from '../src/lib/widths.json'

const set = (text) => fromText(text)

describe('type', () => {
  it('has widths that can always be filled exactly', () => {
    for (const [token, width] of Object.entries(WIDTHS)) expect(width % STEP, token).toBe(0)
    for (const { width } of Object.values(SPACES)) expect(width % STEP).toBe(0)
    expect(MEASURE).toBe(20 * EM)
  })

  it('makes an m wider than an i, unlike a typewriter', () => {
    expect(widthOf('m')).toBeGreaterThan(2 * widthOf('i'))
  })

  it('turns typed text into pieces the case holds', () => {
    expect(fromText('Café, 5 — ok’')).toEqual(['C', 'a', 'f', 'e', ',', '~3', '5', '~3', '–', '~3', 'o', 'k', "'"])
    expect(fromText('日本~')).toEqual([])
  })

  it('runs out of sorts but never out of spaces', () => {
    const lines = [Array(14).fill('e'), [], [], []]
    expect(left(lines, 'e')).toBe(0)
    expect(refusal(lines, 1, 'e')).toMatch(/Out of sorts: all 14/)
    expect(refusal(lines, 1, '~3')).toBeNull()
    expect(refusal(lines, 1, '€')).toMatch(/no “€”/)
    expect(TOTAL_SORTS).toBe(Object.keys(WIDTHS).reduce((n, t) => n + supply(t), 0))
  })

  it('refuses a piece that is too wide for what is left of the line', () => {
    const line = Array(19).fill('~m')
    expect(refusal([line], 0, 'W')).toMatch(/No room/)
    expect(refusal([line], 0, 'e')).toBeNull()
  })

  it.each([[5, 'half a point'], [10, '1 point'], [15, '1½ points'], [595, '59½ points'], [0, '0 points']])('says %i units as "%s"', (units, words) => {
    expect(points(units)).toBe(words)
  })
})

describe('justification', () => {
  it('fills every possible gap exactly, and never with more pieces than greed would use', () => {
    const widths = Object.values(SPACES).map((s) => s.width).sort((a, b) => b - a)
    for (let gap = 0; gap <= MEASURE; gap += STEP) {
      const pieces = fill(gap)
      expect(lineWidth(pieces)).toBe(gap)
      let rest = gap
      let greedy = 0
      for (const w of widths) { greedy += Math.floor(rest / w); rest %= w }
      expect(pieces.length).toBeLessThanOrEqual(greedy)
    }
    expect(fill(55)).toEqual(['~4', '~5'])
    expect(() => fill(3)).toThrow(RangeError)
  })

  it.each([['range left', rangeLeft], ['centre', centre], ['spread', spread]])('%s leaves the line tight and the words alone', (_, how) => {
    for (const text of ['Good type is like good bread', 'a b', 'Quoin', 'odd  gaps   here']) {
      const line = how(set(text))
      expect(slackOf(line), text).toBe(0)
      expect(readLine(line)).toBe(text.replace(/ +/g, ' '))
      expect(how(line)).toEqual(line) // doing it twice changes nothing
    }
  })

  it('spreads the slack evenly, to within one piece of copper', () => {
    const line = spread(set('one two three four'))
    const gaps = []
    let run = 0
    for (const t of line) {
      if (isSort(t)) { if (run) gaps.push(run); run = 0 } else run += widthOf(t)
    }
    expect(gaps).toHaveLength(3)
    expect(Math.max(...gaps) - Math.min(...gaps)).toBeLessThanOrEqual(STEP)
    expect(isSort(line[0]) && isSort(line.at(-1))).toBe(true)
  })

  it('puts a line in the middle, to within one piece of copper', () => {
    const line = centre(set('Quoin'))
    const start = line.findIndex(isSort)
    const before = lineWidth(line.slice(0, start))
    const after = lineWidth(line.slice(line.findLastIndex(isSort) + 1))
    expect(after - before).toBeGreaterThanOrEqual(0)
    expect(after - before).toBeLessThanOrEqual(STEP)
  })

  it('notices a hole between words', () => {
    expect(widestGap(spread(set('a b')))).toBeGreaterThan(1000)
    expect(widestGap(set('a b'))).toBe(40)
    expect(widestGap(rangeLeft(set('ab')))).toBe(0) // the space at the end is not a hole
    expect(trim(['~3', '~m'])).toEqual([])
  })
})

describe('the address', () => {
  it('carries a job there and back', () => {
    const lines = [spread(set('Set it backwards!')), centre(set("p's & q's")), [], []]
    const job = { lines, ink: 'red', paper: 'pink', ornament: 'star', second: 'green' }
    const query = Object.fromEntries(new URLSearchParams(Object.entries(writeJob(job))))
    expect(readJob(query)).toEqual({ ...job })
    expect(writeJob(readJob({}))).toEqual({})
  })

  it('drops whatever could not have come from the bench', () => {
    expect(readLines('ab€~x~3|c|d|e|f').map(writeLines_)).toEqual(['ab~3', 'c', 'd', 'e'])
    expect(lineWidth(readLines('~m'.repeat(50))[0])).toBe(MEASURE)
    expect(readLines('q'.repeat(9))[0]).toHaveLength(2)
    expect(readJob({ ink: 'constructor', orn: '__proto__' })).toMatchObject({ ink: 'blue', ornament: 'none' })
  })

  it('sets as much of a name as there is type for', () => {
    expect(setName('Zoë')).toEqual(['Z', 'o', 'e'])
    expect(setName('')).toEqual([])
    expect(writeLines(emptyLines())).toBe('|||')
  })
})
const writeLines_ = (line) => line.join('')

describe('the bench', () => {
  const type = (state, text) => fromText(text).reduce((s, token) => bench(s, { type: 'put', token }), state)

  it('puts letters in at the caret', () => {
    let s = type(start(), 'ct')
    s = bench(bench(s, { type: 'move', by: -1 }), { type: 'put', token: 'a' })
    expect(readLine(s.lines[0])).toBe('cat')
    expect(s.caret).toBe(2)
    s = bench(s, { type: 'back' })
    s = bench(s, { type: 'delete' })
    expect(readLine(s.lines[0])).toBe('c')
  })

  it('keeps the caret on the line', () => {
    const s = type(start(), 'ab')
    expect(bench(s, { type: 'move', by: 9 }).caret).toBe(2)
    expect(bench(s, { type: 'move', to: -4 }).caret).toBe(0)
    expect(bench(s, { type: 'line', at: 99 }).at).toBe(3)
    expect(bench(bench(s, { type: 'move', to: 0 }), { type: 'back' }).lines).toEqual(s.lines)
  })

  it('drops a loose line and says how loose it was, without losing it', () => {
    let s = bench(type(start(), 'pie'), { type: 'lift' })
    expect(s.pied).toBe(0)
    expect(s.say).toMatch(/Line 1 was \d+½? points short/)
    s = bench(s, { type: 'pick-up' })
    expect(readLine(s.lines[0])).toBe('pie')
    s = bench(s, { type: 'fill', how: 'centre' })
    expect(holds(s.lines)).toBe(true)
    expect(bench(s, { type: 'lift' }).pied).toBeNull()
  })

  it('does not call an empty stick or a line of spaces a job', () => {
    expect(holds(emptyLines())).toBe(false)
    expect(bench(start(), { type: 'lift' }).say).toMatch(/nothing in the stick/)
    expect(bench(start(), { type: 'fill', how: 'left' }).say).toMatch(/letters first/)
  })

  it('undoes one thing at a time', () => {
    let s = bench(type(start(), 'ab'), { type: 'clear' })
    s = bench(s, { type: 'undo' })
    expect(readLine(s.lines[0])).toBe('ab')
    s = bench(bench(bench(s, { type: 'undo' }), { type: 'undo' }), { type: 'undo' })
    expect(s.lines).toEqual(emptyLines())
    expect(() => bench(s, { type: 'nonsense' })).toThrow()
  })
})
