import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import contract from '../../contract/examples.json'
import Exploded from '../src/components/Exploded.jsx'
import { Buttons } from '../src/components/Odds.jsx'
import { rubber } from '../src/components/bits/PullSlider.jsx'
import { SIZE, drawings } from '../src/drawings/index.jsx'
import { clock, evidence, longDate, plural, verdict } from '../src/lib/words.js'
import { withFilters } from '../src/pages/Ledger.jsx'

describe('drawings', () => {
  it.each(contract.items.items.map((i) => [i.id, i.parts.map((p) => p.id)]))('%s has exactly the parts the API knows', (id, parts) => {
    expect(drawings[id].parts.flatMap((p) => p.id ?? []).sort()).toEqual([...parts].sort())
  })

  it.each(Object.entries(drawings))('%s keeps its numbers on the page at every setting', (_, drawing) => {
    for (const part of drawing.parts.filter((p) => p.id)) {
      for (const open of [0, 1]) {
        const x = part.pin[0] + part.by[0] * open
        const y = part.pin[1] + part.by[1] * open
        expect(x).toBeGreaterThan(14)
        expect(x).toBeLessThan(SIZE.width - 14)
        expect(y).toBeGreaterThan(14)
        expect(y).toBeLessThan(SIZE.height - 14)
      }
    }
  })

  it('moves each part in proportion to how far apart it is', () => {
    const at = (open) => {
      const { container, unmount } = render(<Exploded item="toaster" open={open} />)
      const move = container.querySelector('[data-part="case"] > g').style.transform
      unmount()
      return move
    }
    expect(at(0)).toBe('translate(0px, 0px)')
    expect(at(0.5)).toBe('translate(0px, -52px)')
  })
})

describe('words', () => {
  it('says times and dates like a person', () => {
    expect([clock('10:00'), clock('10:30'), clock('12:30'), clock('13:00')]).toEqual(['10am', '10.30am', '12.30pm', '1pm'])
    expect(longDate('2027-01-09')).toBe('Saturday 9 January')
    expect([plural(1, 'bench', 'benches'), plural(1200, 'job')]).toEqual(['1 bench', '1,200 jobs'])
  })

  it.each([[0.95, 'Nearly always'], [0.7, 'Usually'], [0.5, 'Could go either way'], [0.25, 'Not often'], [0.05, 'Hardly ever']])(
    'a chance of %s is "%s"',
    (chance, words) => expect(verdict({ chance })).toBe(words),
  )

  it('owns up when there is little to go on', () => {
    expect(evidence({ tried: 0, fixed: 0, low: 0.3, high: 0.8 })).toMatch(/guess/)
    expect(evidence({ tried: 6, fixed: 4, low: 0.4, high: 0.8 })).toMatch(/4 of the 6.*isn't many/)
    expect(evidence({ tried: 60, fixed: 40, low: 0.6, high: 0.72 })).not.toMatch(/isn't many/)
  })
})

it('odds are a picture with words behind it', () => {
  const { container } = render(<Buttons count={7} />)
  expect(screen.getByRole('img', { name: 'About 7 in 10' })).toBeInTheDocument()
  expect(container.querySelectorAll('.is-on')).toHaveLength(7)
})

it('the rubber band resists more the further it goes', () => {
  expect(rubber(0)).toBe(0)
  expect(rubber(20) - rubber(10)).toBeLessThan(rubber(10))
  expect(rubber(5000)).toBeLessThanOrEqual(28)
})

it('changing a filter goes back to the first page', () => {
  expect(withFilters('?q=moth&page=4', { outcome: 'fixed' })).toBe('/ledger?q=moth&outcome=fixed')
  expect(withFilters('?q=moth', { page: 2 })).toBe('/ledger?q=moth&page=2')
  expect(withFilters('?q=moth', { q: '' })).toBe('/ledger')
})
