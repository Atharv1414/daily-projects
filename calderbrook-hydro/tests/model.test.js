import { describe, expect, it } from 'vitest'
import { CATEGORIES, GRANTS, filterGrants, totalsByYear } from '../src/lib/fund.js'
import { SCHEME, headAt, screwEfficiency, weirState, yearlyYield } from '../src/lib/hydro.js'
import { records } from '../src/lib/records.js'
import { durationCurve, exceedance, generateYear, qPercentile } from '../src/lib/river.js'
import { buildHash, parseHash } from '../src/lib/router.js'
import { OFFER, amountError, parseAmount, projection, validateInterest } from '../src/lib/shares.js'
import { CAPACITY, placesLeft, reference, tourSlots, validateBooking } from '../src/lib/tours.js'

describe('river', () => {
  it('generates the same seeded year every time, one value per day', () => {
    const a = generateYear(2025)
    const b = generateYear(2025)
    expect(a).toHaveLength(365)
    expect(a.map((d) => d.q)).toEqual(b.map((d) => d.q))
    expect(a[0].date.toISOString().slice(0, 10)).toBe('2025-10-01')
  })

  it('is wetter in winter than in summer, never dry', () => {
    const flows = generateYear(2025)
    const mean = (m) => {
      const xs = flows.filter((f) => f.date.getUTCMonth() === m).map((f) => f.q)
      return xs.reduce((s, x) => s + x, 0) / xs.length
    }
    expect(mean(0)).toBeGreaterThan(mean(6) * 1.8)
    expect(Math.min(...flows.map((f) => f.q))).toBeGreaterThanOrEqual(0.22)
  })

  it('orders percentiles and exceedance consistently', () => {
    const flows = generateYear(2024)
    const q95 = qPercentile(flows, 95)
    const q10 = qPercentile(flows, 10)
    expect(q95).toBeLessThan(qPercentile(flows, 50))
    expect(q10).toBeGreaterThan(qPercentile(flows, 50))
    expect(exceedance(flows, q95)).toBeGreaterThanOrEqual(0.94)
    expect(exceedance(flows, 0)).toBe(1)
    const curve = durationCurve(flows, 20)
    expect(curve[0].q).toBeGreaterThanOrEqual(curve[19].q)
  })
})

describe('the screw', () => {
  it('rests when the river cannot spare the start flow', () => {
    const s = weirState(SCHEME.handsOff + SCHEME.fishPass + SCHEME.startFlow - 0.01)
    expect(s.status).toBe('low')
    expect(s.kw).toBe(0)
    expect(s.screw).toBe(0)
  })

  it('always leaves the hands-off flow in the river and feeds the fish pass', () => {
    for (const q of [0.3, 1, 2.5, 4, 9]) {
      const s = weirState(q)
      expect(s.screw).toBeLessThanOrEqual(Math.max(0, q - SCHEME.handsOff - SCHEME.fishPass) + 1e-9)
      expect(s.screw + s.spill + s.fish).toBeCloseTo(q, 9)
    }
  })

  it('is capped at the design flow and spills the rest', () => {
    const s = weirState(8)
    expect(s.status).toBe('full')
    expect(s.screw).toBe(SCHEME.designFlow)
    expect(s.spill).toBeCloseTo(8 - SCHEME.designFlow - SCHEME.fishPass, 9)
  })

  it('stops for floods and loses head as the tailwater rises', () => {
    expect(weirState(20).status).toBe('flood')
    expect(weirState(20).kw).toBe(0)
    expect(headAt(4)).toBe(SCHEME.nominalHead)
    expect(headAt(10)).toBeLessThan(SCHEME.nominalHead)
    expect(headAt(100)).toBe(0.8)
  })

  it('uses P = rho g Q H eta', () => {
    const s = weirState(3.5)
    const expected = (1000 * 9.81 * s.screw * s.head * s.efficiency) / 1000
    expect(s.kw).toBeCloseTo(expected, 9)
    expect(s.kw).toBeGreaterThan(50)
    expect(s.kw).toBeLessThan(65)
  })

  it('has a flat-topped efficiency curve', () => {
    expect(screwEfficiency(0)).toBe(0)
    expect(screwEfficiency(0.5)).toBeGreaterThan(0.8)
    expect(screwEfficiency(1) - screwEfficiency(0.5)).toBeLessThan(0.05)
  })

  it('produces a plausible year for a ~60 kW community scheme', () => {
    const y = yearlyYield(generateYear(2025))
    expect(y.mwh).toBeGreaterThan(150)
    expect(y.mwh).toBeLessThan(260)
    expect(y.capacityFactor).toBeGreaterThan(0.3)
    expect(y.capacityFactor).toBeLessThan(0.5)
    expect(y.months).toHaveLength(12)
    expect(y.fund).toBeCloseTo(y.income * SCHEME.fundShare, 6)
  })

  it('pays in more than it has granted since 2019', () => {
    const r = records()
    expect(r.years).toHaveLength(7)
    expect(r.fundIn).toBeGreaterThan(r.granted)
  })
})

describe('share offer', () => {
  it.each([
    ['1000', 1000],
    ['£1,000', 1000],
    [' 250 ', 250],
    ['12.50', null],
    ['abc', null],
  ])('parses %s', (raw, expected) => {
    expect(parseAmount(raw)).toBe(expected)
  })

  it('enforces the minimum and maximum holding', () => {
    expect(amountError('99')).toMatch(/smallest/)
    expect(amountError('20001')).toMatch(/largest/)
    expect(amountError('100')).toBeNull()
    expect(amountError('20000')).toBeNull()
  })

  it('returns all the capital and interest only from year two', () => {
    const p = projection(1500)
    expect(p.rows).toHaveLength(OFFER.repayTo)
    expect(p.rows[0].interest).toBe(0)
    expect(p.rows[1].interest).toBeCloseTo(60, 9)
    expect(p.capital).toBeCloseTo(1500, 6)
    expect(p.rows.at(-1).closing).toBeCloseTo(0, 6)
    expect(p.rows.find((r) => r.capital > 0).year).toBe(OFFER.repayFrom)
  })

  it('earns less interest in total than a bullet repayment would', () => {
    const p = projection(10000)
    expect(p.interest).toBeLessThan(10000 * OFFER.targetRate * (OFFER.repayTo - 1))
    expect(p.interest).toBeGreaterThan(0)
  })

  it('reports every problem on the interest form', () => {
    const errors = validateInterest({ name: ' ', email: 'nope', postcode: '123', amount: '5', adult: false, risk: false })
    expect(Object.keys(errors).sort()).toEqual(['adult', 'amount', 'email', 'name', 'postcode', 'risk'])
    expect(validateInterest({ name: 'Ann', email: 'ann@example.co.uk', postcode: 'hx7 8ad', amount: '500', adult: true, risk: true })).toEqual({})
  })
})

describe('fund', () => {
  it('filters by kind, year and text together', () => {
    expect(filterGrants(GRANTS, { category: 'warmth' }).every((g) => g.category === 'warmth')).toBe(true)
    expect(filterGrants(GRANTS, { year: '2023' }).every((g) => g.year === 2023)).toBe(true)
    expect(filterGrants(GRANTS, { q: 'HEAT PUMP' }).length).toBeGreaterThan(0)
    expect(filterGrants(GRANTS, { category: 'young', q: 'heat pump' })).toEqual([])
  })

  it('totals by year add up to the list', () => {
    const rows = totalsByYear(GRANTS)
    const sum = rows.reduce((s, r) => s + r.total, 0)
    expect(sum).toBe(GRANTS.reduce((s, g) => s + g.amount, 0))
    for (const r of rows) expect(Object.keys(CATEGORIES).reduce((s, k) => s + r[k], 0)).toBe(r.total)
  })
})

describe('walks', () => {
  const slots = tourSlots()

  it('runs two walks every Saturday from March to October', () => {
    expect(slots.every((s) => new Date(`${s.date}T00:00:00Z`).getUTCDay() === 6)).toBe(true)
    expect(slots[0].date).toBe('2027-03-06')
    expect(slots.at(-1).date.slice(0, 7)).toBe('2027-10')
    expect(slots.some((s) => placesLeft(s) === 0)).toBe(true)
  })

  it('refuses more people than there are places', () => {
    const slot = { id: 'x', taken: CAPACITY - 2 }
    expect(validateBooking({ size: '3', name: 'A', email: 'a@b.co' }, slot).size).toMatch(/Only 2/)
    expect(validateBooking({ size: '2', name: 'A', email: 'a@b.co' }, slot)).toEqual({})
    expect(validateBooking({ size: '2', name: 'A', email: 'a@b.co' }, slot, 1).size).toMatch(/Only 1/)
    expect(validateBooking({ size: '1', name: '', email: 'bad' }, null)).toHaveProperty('slot')
  })

  it('makes a stable, readable reference', () => {
    expect(reference('2027-04-03T10:30', 'Ann Lee', 2)).toBe(reference('2027-04-03T10:30', ' ann lee ', 2))
    expect(reference('2027-04-03T10:30', 'Ann Lee', 2)).toMatch(/^CB-[0-9A-Z]{6}$/)
  })
})

describe('router', () => {
  it('round-trips paths and queries', () => {
    expect(parseHash('#/river?day=2025-12-18')).toEqual({ path: '/river', query: { day: '2025-12-18' } })
    expect(buildHash('/fund', { category: 'warmth', year: '', q: undefined })).toBe('#/fund?category=warmth')
    expect(parseHash('')).toEqual({ path: '/', query: {} })
  })
})
