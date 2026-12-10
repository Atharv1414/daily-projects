import { describe, expect, it } from 'vitest'
import { addToBasket, removeFromBasket } from '../src/lib/basket.js'
import { crossingRisk } from '../src/lib/crossing.js'
import { applyFilters, cropCounts, readFilters } from '../src/lib/filters.js'
import { canSow, longDate, rangeText } from '../src/lib/months.js'
import { mottle } from '../src/lib/seedArt.js'
import { chanceOfAtLeast, seedsToSow } from '../src/lib/sowing.js'
import { layoutTree, lineOf } from '../src/lib/tree.js'
import { contract } from './mockApi.js'

const varieties = contract.examples['/varieties']

describe('rules shared with the API', () => {
  it.each(contract.sowing)('sows $seeds seeds for $plants plants at $germination', ({ plants, germination, seeds }) => {
    expect(seedsToSow(plants, germination)).toBe(seeds)
  })
  it.each(contract.crossing)('judges crossing the same way: $level', ({ rule, seed, level, reasons }) => {
    expect(crossingRisk(rule, seed)).toEqual({ level, reasons })
  })
  it('handles certain and hopeless seed', () => {
    expect(chanceOfAtLeast(5, 5, 1)).toBe(1)
    expect(chanceOfAtLeast(1, 50, 0)).toBe(0)
    expect(seedsToSow(0, 0.5)).toBe(0)
  })
})

describe('months', () => {
  it('reads sowing windows', () => {
    const tomato = varieties.find((v) => v.crop === 'Tomato')
    expect(canSow(tomato, 3)).toBe(true)
    expect(canSow(tomato, 6)).toBe(false)
    expect(rangeText([3, 3])).toBe('March')
    expect(rangeText(null)).toBeNull()
    expect(longDate('2026-10-04')).toBe('4 October 2026')
  })
})

describe('filters', () => {
  it('ignores nonsense in the address', () => {
    expect(readFilters('?sow=13&easy=yes&crop=')).toEqual({ q: '', crop: '', sow: 0, easy: false, risk: false })
  })
  it('combines filters', () => {
    const found = applyFilters(varieties, readFilters('?crop=Pea&sow=3'))
    expect(found.length).toBeGreaterThan(0)
    expect(found.every((v) => v.crop === 'Pea' && canSow(v, 3))).toBe(true)
    expect(applyFilters(varieties, readFilters('?q=MAGPIE')).map((v) => v.slug)).toEqual(['magpie-nell'])
  })
  it('counts each crop as if it were chosen', () => {
    const filters = readFilters('?crop=Pea&risk=1')
    for (const [crop, count] of cropCounts(varieties, filters)) {
      expect(applyFilters(varieties, { ...filters, crop })).toHaveLength(count)
    }
  })
})

describe('family tree', () => {
  const all = varieties.map((v) => contract.examples[`/varieties/${v.slug}`].tree.batches)
  it('places every harvest without overlaps and after its parent', () => {
    for (const batches of all) {
      const { nodes, links } = layoutTree(batches)
      expect(nodes).toHaveLength(batches.length)
      expect(links).toHaveLength(batches.length - 1)
      expect(new Set(nodes.map((n) => `${n.year}:${n.row}`)).size).toBe(nodes.length)
      for (const { from, to } of links) expect(to.year).toBeGreaterThan(from.year)
    }
  })
  it('follows a line back to the founder', () => {
    for (const batches of all) {
      const last = batches.at(-1)
      const line = lineOf(batches, last.id)
      expect(line).toHaveLength(last.generation + 1)
      expect(line.at(-1)).toBe(batches[0].id)
    }
    expect(lineOf(all[0], 'nope')).toEqual([])
  })
})

describe('small things', () => {
  it('marks the same bean the same way every time', () => {
    expect(mottle('painted-drum')).toEqual(mottle('painted-drum'))
    expect(mottle('painted-drum')).not.toEqual(mottle('rooks-egg'))
  })
  it('keeps one of each in the basket', () => {
    addToBasket('a')
    addToBasket('b')
    addToBasket('a')
    expect(JSON.parse(window.localStorage.getItem('haverseed.basket'))).toEqual(['b', 'a'])
    removeFromBasket('b')
    expect(JSON.parse(window.localStorage.getItem('haverseed.basket'))).toEqual(['a'])
  })
})
