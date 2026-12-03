import { describe, expect, it } from 'vitest'
import { emptyRow, newIdempotencyKey, toPayload, validateDonation } from '../src/lib/donation.js'
import { coverText, formatDate, formatKg, formatPercent, shelfFill } from '../src/lib/format.js'
import { CATEGORY_ORDER, parcelTemplate, totalItems } from '../src/lib/parcel.js'
import { encodeList, parseList, suggestions, toggle } from '../src/lib/shopping.js'
import { paths } from '../src/api.js'
import { tinCount } from '../src/components/Shelf.jsx'
import { contract } from './mockApi.js'

describe('parcel template', () => {
  it.each(Object.entries(contract.templates))('matches the API for household %s', (key, expected) => {
    const [adults, children] = key.split('-').map(Number)
    expect(parcelTemplate(adults, children)).toEqual(expected)
  })

  it('covers every category in display order', () => {
    expect(Object.keys(parcelTemplate(1, 0)).sort()).toEqual([...CATEGORY_ORDER].sort())
    expect(totalItems(parcelTemplate(1, 0))).toBe(13)
  })

  it.each([
    [0, 1],
    [1, -1],
    [7, 6],
    [1.5, 0],
  ])('rejects impossible household %d adults %d children', (a, c) => {
    expect(() => parcelTemplate(a, c)).toThrow(RangeError)
  })
})

describe('shopping list in the address', () => {
  const known = new Set(['tea', 'coffee', 'soap'])
  it('drops unknown and duplicate items', () => {
    expect(parseList('tea,caviar,tea, soap', known)).toEqual(['tea', 'soap'])
    expect(parseList(null, known)).toEqual([])
  })
  it('encodes in a stable order and toggles items', () => {
    expect(encodeList(['tea', 'coffee'])).toBe('coffee,tea')
    expect(toggle(['tea'], 'tea')).toEqual([])
    expect(toggle(['tea'], 'soap')).toEqual(['tea', 'soap'])
  })
  it('suggests only products from short categories, most urgent first', () => {
    const { needs } = contract.examples['/shelf']
    const items = contract.examples['/catalogue'].items
    const picked = suggestions(needs, items)
    const order = needs.map((n) => n.category)
    expect(picked.length).toBeGreaterThan(0)
    const positions = picked.map((i) => order.indexOf(i.category))
    expect(positions.every((p) => p >= 0)).toBe(true)
    expect(positions).toEqual([...positions].sort((a, b) => a - b))
  })
})

describe('formatting', () => {
  it('writes dates and quantities the British way', () => {
    expect(formatDate('2026-12-03')).toBe('3 Dec 2026')
    expect(formatKg(9105.7)).toBe('9,106 kg')
    expect(formatPercent(0.0559)).toBe('5.6%')
  })
  it('describes days of cover in words', () => {
    expect(coverText(null)).toBe('not used lately')
    expect(coverText(0.4)).toBe('less than a day left')
    expect(coverText(1.5)).toBe('1 day left')
    expect(coverText(12.4)).toBe('12 days left')
  })
  it('fills a shelf compartment by four weeks of cover', () => {
    expect(shelfFill(0)).toBeCloseTo(0.04)
    expect(shelfFill(14)).toBe(0.5)
    expect(shelfFill(400)).toBe(1)
    expect(tinCount(28)).toBe(12)
    expect(tinCount(0)).toBe(0)
  })
})

describe('donation form', () => {
  const good = { source: 'public', donor: 'Mrs Example', rows: [{ sku: 'tea', quantity: '3', bestBefore: '2027-01-01' }] }
  it('accepts a complete donation and builds the API payload', () => {
    expect(validateDonation(good, '2026-12-03').valid).toBe(true)
    expect(toPayload(good)).toEqual({
      source: 'public',
      donor: 'Mrs Example',
      lines: [{ sku: 'tea', quantity: 3, best_before: '2027-01-01' }],
    })
  })
  it('explains every problem next to its field', () => {
    const { errors, valid } = validateDonation({ source: '', donor: 'x', rows: [emptyRow()] }, '2026-12-03')
    expect(valid).toBe(false)
    expect(errors.source).toMatch(/where/)
    expect(errors.donor).toMatch(/2 letters/)
    expect(errors.rows[0]).toEqual({ sku: 'Choose an item.', bestBefore: 'Enter the best-before date.' })
  })
  it('rejects quantities outside 1 to 500 and counts past-dated lines', () => {
    const form = { ...good, rows: [{ sku: 'tea', quantity: '0', bestBefore: '2026-11-01' }] }
    const check = validateDonation(form, '2026-12-03')
    expect(check.errors.rows[0].quantity).toMatch(/1 to 500/)
    expect(check.pastDated).toBe(1)
  })
  it('makes idempotency keys the API accepts', () => {
    const key = newIdempotencyKey()
    expect(key).toMatch(/^[A-Za-z0-9_-]{8,80}$/)
    expect(newIdempotencyKey()).not.toBe(key)
  })
})

describe('API paths', () => {
  it('builds stock URLs in the same order as the recorded contract', () => {
    expect(paths.stock({ expiringWithin: 30 })).toBe('/stock?expiring_within_days=30&page=1&page_size=25')
    expect(Object.keys(contract.examples)).toContain(paths.stock({ expiringWithin: 30 }))
    expect(paths.stock({ category: 'sauces', page: 2 })).toBe('/stock?category=sauces&page=2&page_size=25')
  })
})
