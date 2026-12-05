import { describe, expect, it } from 'vitest'
import contract from '../../contract/contract.json'
import { CATALOGUE } from '../src/lib/catalogue.js'
import { deliveryZone, evaluate, nest, pieces, roundDiv } from '../src/lib/engine.js'

describe('shared contract', () => {
  it('the JavaScript catalogue is identical to the API catalogue', () => {
    expect(CATALOGUE).toEqual(contract.catalogue)
  })

  it.each(contract.pricing_cases.map((c) => [c.name, c]))('%s', (_name, c) => {
    const result = evaluate(c.design)
    if (c.expected.ok) {
      expect(result.ok).toBe(true)
      expect(result.price).toEqual(c.expected.price)
    } else {
      expect(result.problems).toEqual(c.expected.problems)
    }
  })
})

describe('engine details', () => {
  it('rounds half up like the API', () => {
    expect(roundDiv(5, 10)).toBe(1)
    expect(roundDiv(4, 10)).toBe(0)
    expect(roundDiv(15, 10)).toBe(2)
  })

  it('maps postcodes to delivery zones', () => {
    expect(deliveryZone('s11 8ya')).toBe('A')
    expect(deliveryZone('OX4 1AA')).toBe('B')
    expect(deliveryZone('G2 3BZ')).toBe('C')
    expect(deliveryZone('BT1 1AA')).toBeNull()
  })

  it('shortens returns and shares blanks when they fit', () => {
    const cut = pieces({ runs: [{ length: 1900, depth: 600 }, { length: 2500, depth: 600 }] })
    expect(cut.map((p) => p.length)).toEqual([1900, 1900])
    const n = nest(cut)
    expect(n.blanks).toHaveLength(1)
    expect(n.blanks[0].length).toBe(4000)
  })
})
