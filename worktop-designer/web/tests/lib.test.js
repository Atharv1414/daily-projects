import { describe, expect, it } from 'vitest'
import { route } from '../src/App.jsx'
import { DEFAULT_DESIGN, designFromSearch, searchFromDesign, withShape } from '../src/lib/designUrl.js'
import { hours, pounds, weekLabel } from '../src/lib/format.js'

describe('design in the address bar', () => {
  it('round-trips a full design', () => {
    const design = {
      ...DEFAULT_DESIGN,
      shape: 'u',
      runs: [{ length: 3000, depth: 620 }, { length: 1800, depth: 600 }, { length: 1900, depth: 600 }],
      timber: 'walnut', thickness: 30, edge: 'bullnose', finish: 'hardwax', fitting: true,
      cutouts: [{ kind: 'hob', piece: 2, offset: 700 }, { kind: 'tap', piece: 0, offset: 1800 }],
    }
    expect(designFromSearch(searchFromDesign(design))).toEqual(design)
  })

  it('falls back safely on nonsense', () => {
    const d = designFromSearch('?shape=zigzag&runs=abcx-4&timber=pine&cut=laser.9.x&t=99')
    expect(d.shape).toBe('straight')
    expect(d.runs).toEqual([{ length: 2400, depth: 620 }])
    expect(d.timber).toBe('oak')
    expect(d.thickness).toBe(40)
    expect(d.cutouts).toEqual([{ kind: 'hob', piece: 9, offset: 600 }])
  })

  it('uses the sample design when the address has no design', () => {
    expect(designFromSearch('?ref=AJ-K7TCH3')).toBe(DEFAULT_DESIGN)
  })

  it('keeps typed runs and drops cut-outs on removed pieces when the shape changes', () => {
    const u = withShape({ ...DEFAULT_DESIGN, cutouts: [{ kind: 'hob', piece: 1, offset: 800 }] }, 'straight')
    expect(u.runs).toEqual([DEFAULT_DESIGN.runs[0]])
    expect(u.cutouts).toEqual([])
  })
})

describe('formatting and routing', () => {
  it('formats money, hours and weeks the British way', () => {
    expect(pounds(123456)).toBe('£1,234.56')
    expect(hours(137)).toBe('13.7 h')
    expect(weekLabel('2027-01-04')).toBe('4 Jan')
  })

  it('routes quote references case-insensitively', () => {
    expect(route('/quote/aj-k7tch3')).toEqual({ page: 'quote', ref: 'AJ-K7TCH3' })
    expect(route('/design/')).toEqual({ page: 'design' })
    expect(route('/nope')).toEqual({ page: 'missing' })
  })
})
