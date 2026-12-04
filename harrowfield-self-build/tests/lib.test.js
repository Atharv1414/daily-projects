import { describe, expect, it } from 'vitest'
import { boxShadow, convexHull, pointInPolygon, polygonArea, shadowLength } from '../src/lib/geometry.js'
import { dayOfYear, formatClock, fromDayOfYear, londonOffsetMinutes, solarPosition, sunTimes, ukTime } from '../src/lib/sun.js'
import { buildScene, breGardenTest, dayProfile, designBoxes, fits } from '../src/lib/sunStudy.js'
import { estimate, offSouth, orientationFactor, plotSdlt, roofBearings } from '../src/lib/costs.js'
import { DESIGNS, designById } from '../src/data/designs.js'
import { PLOTS, neighboursOf, plotById } from '../src/data/plots.js'
import { SITE } from '../src/data/site.js'
import { buildHash, match, parseHash } from '../src/lib/router.js'
import { configFromQuery, configToQuery } from '../src/lib/config.js'
import { reference, validateEnquiry } from '../src/lib/enquiry.js'

describe('sun', () => {
  it('puts the midsummer noon sun at 90 − latitude + 23.44° over London', () => {
    const sun = solarPosition(new Date(Date.UTC(2026, 5, 21, 12, 2)), 51.5, -0.12)
    expect(sun.elevation).toBeCloseTo(61.94, 1)
    expect(sun.azimuth).toBeGreaterThan(178)
    expect(sun.azimuth).toBeLessThan(182)
  })

  it('finds London sunrise and sunset within two minutes of published times', () => {
    const june = sunTimes(2026, 6, 21, 51.5, -0.12)
    const dec = sunTimes(2026, 12, 21, 51.5, -0.12)
    expect(Math.abs(june.rise - (4 * 60 + 43))).toBeLessThanOrEqual(2)
    expect(Math.abs(june.set - (21 * 60 + 21))).toBeLessThanOrEqual(2)
    expect(Math.abs(dec.rise - (8 * 60 + 4))).toBeLessThanOrEqual(2)
    expect(Math.abs(dec.set - (15 * 60 + 53))).toBeLessThanOrEqual(2)
  })

  it('converts UK clock time to UTC across BST', () => {
    expect(ukTime(2027, 7, 1, 12 * 60).toISOString()).toBe('2027-07-01T11:00:00.000Z')
    expect(ukTime(2027, 1, 15, 12 * 60).toISOString()).toBe('2027-01-15T12:00:00.000Z')
    expect(londonOffsetMinutes(new Date('2027-07-01T00:00:00Z'))).toBe(60)
  })

  it('round-trips day of year and formats clock times', () => {
    expect(dayOfYear(3, 21)).toBe(80)
    expect(fromDayOfYear(2027, 80)).toEqual({ month: 3, day: 21 })
    expect(formatClock(7 * 60 + 5)).toBe('07:05')
  })
})

describe('geometry', () => {
  it('builds a convex hull and tests points inside it', () => {
    const hull = convexHull([{ x: 0, y: 0 }, { x: 2, y: 0 }, { x: 1, y: 1 }, { x: 2, y: 2 }, { x: 0, y: 2 }])
    expect(hull).toHaveLength(4)
    expect(polygonArea(hull)).toBe(4)
    expect(pointInPolygon({ x: 1, y: 1 }, hull)).toBe(true)
    expect(pointInPolygon({ x: 3, y: 1 }, hull)).toBe(false)
  })

  it('casts a shadow as long as the height at 45° and none at night', () => {
    expect(shadowLength(5, 45)).toBeCloseTo(5)
    const square = [{ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 1, y: 1 }, { x: 0, y: 1 }]
    const shadow = boxShadow(square, 5, { elevation: 45, azimuth: 180 })
    expect(Math.max(...shadow.map((p) => p.y))).toBeCloseTo(6)
    expect(boxShadow(square, 5, { elevation: -3, azimuth: 180 })).toBeNull()
  })
})

describe('sun study', () => {
  const scene = (plotId, design, beds, turned) => {
    const plot = plotById(plotId)
    return buildScene(plot, designById(design).variants[beds], turned, neighboursOf(plot))
  }

  it('gives south-facing gardens far more terrace sun in March than north-facing ones', () => {
    const north = dayProfile(scene(3, 'longhouse', 3, false), SITE, 2027, 3, 21)
    const south = dayProfile(scene(12, 'longhouse', 3, false), SITE, 2027, 3, 21)
    expect(south.terraceHours).toBeGreaterThan(north.terraceHours * 2)
  })

  it('turning a Long House gable-on brings sun back to a north terrace', () => {
    const across = dayProfile(scene(3, 'longhouse', 3, false), SITE, 2027, 3, 21).terraceHours
    const turned = dayProfile(scene(3, 'longhouse', 3, true), SITE, 2027, 3, 21).terraceHours
    expect(turned).toBeGreaterThan(across + 2)
  })

  it('passes the BRE garden test on every plot for a typical house', () => {
    for (const plot of PLOTS) {
      expect(breGardenTest(scene(plot.id, 'gablepair', 3, false), SITE).passes).toBe(true)
    }
  })

  it('has no sun anywhere at midnight', () => {
    const profile = dayProfile(scene(12, 'studio', 2, false), SITE, 2027, 6, 21)
    expect(profile.timeline[0].lit).toBe(0)
  })

  it('refuses designs too wide for the plot', () => {
    const plot = plotById(5)
    expect(fits(plot, designBoxes(designById('longhouse').variants[4], false)).ok).toBe(false)
    expect(fits(plot, designBoxes(designById('longhouse').variants[4], true)).ok).toBe(true)
  })
})

describe('costs', () => {
  it.each([[96_000, 0], [150_000, 0], [185_000, 700], [300_000, 4_500]])('SDLT on a %i plot is %i', (price, tax) => {
    expect(plotSdlt(price)).toBe(tax)
  })

  it('rates roof orientation against due south', () => {
    expect(offSouth(180)).toBe(0)
    expect(offSouth(0)).toBe(180)
    expect(orientationFactor(180)).toBe(1)
    expect(orientationFactor(90)).toBeCloseTo(0.8)
    expect(orientationFactor(0)).toBeCloseTo(0.55)
  })

  it('swaps roof slopes when the house is turned', () => {
    const plot = plotById(12)
    expect(roofBearings(plot, designById('longhouse'), false)).toEqual([186, 6])
    expect(roofBearings(plot, designById('longhouse'), true)).toEqual([276, 96])
  })

  it('adds up: lines make the total and stages plus contingency equal the total', () => {
    for (const design of DESIGNS) {
      for (const beds of Object.keys(design.variants)) {
        const e = estimate(plotById(12), design, Number(beds), 2450, false, 4)
        expect(e.lines.reduce((s, l) => s + l.amount, 0)).toBe(e.total)
        expect(e.stages.reduce((s, x) => s + x.amount, 0) + e.contingency).toBe(e.total)
      }
    }
  })

  it('makes better specs cost more', () => {
    const d = designById('courtyard')
    expect(estimate(plotById(9), d, 3, 2850, false, 0).total).toBeGreaterThan(estimate(plotById(9), d, 3, 2150, false, 0).total)
  })
})

describe('address and form logic', () => {
  it('parses and builds hash routes', () => {
    expect(parseHash('#/plots/12?d=studio&b=2')).toEqual({ path: '/plots/12', query: { d: 'studio', b: '2' } })
    expect(parseHash('')).toEqual({ path: '/', query: {} })
    expect(buildHash('/plots', { status: 'available', max: '' })).toBe('#/plots?status=available')
    expect(match('/plots/:id', '/plots/7')).toEqual({ id: '7' })
    expect(match('/plots/:id', '/guide')).toBeNull()
  })

  it('repairs bad configuration from the address', () => {
    const c = configFromQuery({ d: 'castle', b: '9', s: 'gold', pv: '99', t: '-5' })
    expect(c.d).toBe('longhouse')
    expect(c.b).toBe(3)
    expect(c.s).toBe('enhanced')
    expect(c.pv).toBeLessThanOrEqual(5)
    expect(c.t).toBe(13 * 60)
    expect(configFromQuery({ d: 'studio', b: '4' }).b).toBe(3)
    expect(configFromQuery({ d: 'courtyard', b: '2' }).b).toBe(3)
    expect(configFromQuery(configToQuery(c))).toEqual(c)
  })

  it('validates an enquiry the way the form explains it', () => {
    expect(Object.keys(validateEnquiry({ plots: [] }))).toEqual(['name', 'email', 'plots', 'budget', 'finance'])
    const ok = { name: 'Ada', email: 'ada@example.com', phone: '01632 960123', plots: [3], budget: 'Under £350,000', finance: 'Cash', message: '' }
    expect(validateEnquiry(ok)).toEqual({})
    expect(validateEnquiry({ ...ok, email: 'ada@' }).email).toMatch(/like name@example.com/)
    expect(validateEnquiry({ ...ok, phone: '12' }).phone).toBeDefined()
    expect(reference(ok)).toMatch(/^HL-[0-9A-Z]{7}$/)
    expect(reference(ok)).toBe(reference({ ...ok }))
  })
})
