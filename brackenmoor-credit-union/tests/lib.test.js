import { describe, expect, it } from 'vitest'
import { HOURS, branchStatus, twelveHour } from '../src/lib/branch.js'
import { LEGAL_MAX_MONTHLY, RATE_BANDS, affordability, aprFromMonthly, bandFor, compare, levelPayment, paydayAtCap, quote, schedule } from '../src/lib/loans.js'
import { checkBond, normalisePostcode, referenceFor, validateStep } from '../src/lib/membership.js'
import { parsePounds, pounds } from '../src/lib/money.js'
import { buildHash, parseHash } from '../src/lib/router.js'
import { instalments, jarLevels, plan } from '../src/lib/savings.js'

describe('loans', () => {
  it('turns monthly rates into the APRs credit unions publish', () => {
    expect(aprFromMonthly(0.02)).toBeCloseTo(0.2682, 4)
    expect(aprFromMonthly(LEGAL_MAX_MONTHLY)).toBeCloseTo(0.4258, 4)
  })

  it('every band is under the legal 3% a month cap and the bands do not overlap', () => {
    for (const b of RATE_BANDS) expect(b.monthlyRate).toBeLessThan(LEGAL_MAX_MONTHLY)
    for (let i = 1; i < RATE_BANDS.length; i += 1) expect(RATE_BANDS[i].from).toBe(RATE_BANDS[i - 1].to + 1)
    expect(bandFor(99)).toBeNull()
    expect(bandFor(1500).monthlyRate).toBe(0.0125)
  })

  it('matches the representative example to the penny', () => {
    const q = quote(1000, 12)
    expect(q.monthlyPayment).toBe(9456)
    expect(q.rows.at(-1).payment).toBe(9454)
    expect(q.totalRepaid).toBe(113470)
  })

  it.each([[100, 3], [500, 6], [1499, 18], [4999, 36], [15000, 60], [7333, 7]])(
    'schedules for £%i over %i months clear the balance exactly',
    (amount, months) => {
      const rows = schedule(amount * 100, bandFor(amount).monthlyRate, months)
      expect(rows).toHaveLength(months)
      expect(rows.at(-1).balance).toBe(0)
      expect(rows.reduce((s, r) => s + r.principal, 0)).toBe(amount * 100)
    },
  )

  it('handles a zero rate and refuses a zero term', () => {
    expect(levelPayment(1000, 0, 3)).toBe(334)
    expect(() => levelPayment(1000, 0.01, 0)).toThrow(RangeError)
  })

  it('explains why a quote is impossible', () => {
    const q = quote(50, 1)
    expect(q.ok).toBe(false)
    expect(q.errors).toHaveLength(2)
  })

  it('keeps high-cost short-term credit at or under the FCA 100% total cost cap', () => {
    const short = paydayAtCap(50000, 1)
    expect(short.totalInterest).toBe(Math.round(50000 * 0.008 * 30.4))
    const long = paydayAtCap(50000, 12)
    expect(long.totalInterest).toBe(50000)
    expect(long.hitTotalCap).toBe(true)
  })

  it('ranks lenders cheapest first, and is honest when a card beats the union', () => {
    const rows = compare(500, 6)
    expect(rows.map((r) => r.id)).toEqual(['card', 'union', 'overdraft', 'payday'])
    const big = compare(6000, 24)
    expect(big[0].id).toBe('union')
  })

  it('grades affordability against spare money', () => {
    expect(affordability(10000, 2000, 1500).level).toBe('comfortable')
    expect(affordability(25000, 2000, 1500).level).toBe('tight')
    expect(affordability(40000, 2000, 1500).level).toBe('stretched')
    expect(affordability(1000, 900, 1000).level).toBe('stretched')
  })
})

describe('money', () => {
  it.each([['£1,250.50', 1250.5], ['1250', 1250], ['  300 ', 300], ['12.345', NaN], ['abc', NaN], ['', NaN]])('parses %s', (text, expected) => {
    expect(parsePounds(text)).toBe(expected)
  })

  it('formats pence as pounds', () => {
    expect(pounds(123456)).toBe('£1,234.56')
  })
})

describe('savings', () => {
  it('counts pay-days including the first one', () => {
    expect(instalments('2026-12-07', '2026-12-28', 'weekly')).toBe(4)
    expect(instalments('2026-12-07', '2026-12-28', 'fortnightly')).toBe(2)
    expect(instalments('2026-12-07', '2027-06-07', 'monthly')).toBe(7)
    expect(instalments('2026-12-07', '2026-12-01', 'weekly')).toBe(0)
  })

  it('rounds each saving up to the next 50p and reaches the goal', () => {
    const p = plan({ target: 400, saved: 25, from: '2026-12-07', by: '2027-11-01', frequency: 'weekly' })
    expect(p.ok).toBe(true)
    expect(p.each % 50).toBe(0)
    expect(p.each * p.instalments).toBeGreaterThanOrEqual(37500)
    expect(p.each * (p.instalments - 1)).toBeLessThan(37500 + 50 * p.instalments)
  })

  it('reports problems instead of a plan', () => {
    const p = plan({ target: 0, from: '2026-12-07', by: '2026-01-01' })
    expect(p.ok).toBe(false)
    expect(p.errors).toEqual(['Enter how much you want to save.', 'Pick a date after today.'])
  })

  it('treats a goal already met as reached', () => {
    expect(plan({ target: 100, saved: 150, from: '2026-12-07', by: '2027-01-01' }).reached).toBe(true)
  })

  it('jar levels never exceed full and rise monotonically', () => {
    const { now, marks } = jarLevels(400, 100, 1000, 40)
    expect(now).toBe(0.25)
    expect(marks.at(-1).level).toBe(1)
    for (let i = 1; i < marks.length; i += 1) expect(marks[i].level).toBeGreaterThanOrEqual(marks[i - 1].level)
  })
})

describe('membership', () => {
  it.each([['bk3 2lt', 'BK3 2LT'], ['EL12AB', 'EL1 2AB'], ['SW1A 1AA', 'SW1A 1AA'], ['12345', null], ['', null]])('normalises %s', (input, out) => {
    expect(normalisePostcode(input)).toBe(out)
  })

  it('checks the common bond', () => {
    expect(checkBond({ postcode: 'bk3 2lt', relation: 'live' }).ok).toBe(true)
    expect(checkBond({ postcode: 'BK12 1AA', relation: 'live' }).reason).toBe('outside')
    expect(checkBond({ postcode: 'nonsense', relation: 'live' }).reason).toBe('format')
  })

  it('validates each application step with helpful messages', () => {
    const today = '2026-12-07'
    const about = validateStep('about', { firstName: 'A', lastName: '', dob: '2012-01-01', email: 'nope', phone: '123' }, today)
    expect(Object.keys(about).sort()).toEqual(['dob', 'email', 'lastName', 'phone'])
    expect(about.dob).toMatch(/16 or over/)
    expect(validateStep('about', { firstName: 'A', lastName: 'B', dob: '1990-02-03', email: 'a@b.co', phone: '01632 960 123' }, today)).toEqual({})
    expect(validateStep('bond', { relation: 'work', postcode: 'BK2 1AA', employer: '' }, today)).toEqual({ employer: 'Enter where you work or study.' })
    expect(validateStep('savings', { deposit: '0.5', frequency: 'weekly' }, today).deposit).toMatch(/at least £1/)
    expect(validateStep('savings', { deposit: '2000', frequency: 'weekly' }, today).deposit).toMatch(/up to £1,000/)
    expect(validateStep('review', { terms: false }, today).terms).toBeDefined()
  })

  it('makes a reference in a stable format', () => {
    expect(referenceFor({ lastName: 'Okafor', postcode: 'BK3 2LT' }, 1)).toMatch(/^BCU-\d{6}$/)
  })
})

describe('branch and router', () => {
  it('works out opening in UK time across the clock change', () => {
    // Monday 7 Dec 2026, 10:00 GMT: open. Sunday: closed until Monday.
    expect(branchStatus(new Date('2026-12-07T10:00:00Z'))).toEqual({ open: true, text: 'Open now until 4pm' })
    expect(branchStatus(new Date('2026-12-06T12:00:00Z')).text).toBe('Closed. Opens tomorrow at 9.30am')
    // Thursday 2 July 2026 at 17:45 UTC is 18:45 BST: just after the late close.
    expect(branchStatus(new Date('2026-07-02T17:45:00Z')).text).toBe('Closed. Opens tomorrow at 9.30am')
    expect(HOURS).toHaveLength(7)
    expect(twelveHour('18:30')).toBe('6.30pm')
  })

  it('round-trips routes and drops empty query values', () => {
    expect(parseHash('#/borrow?amount=500&months=6')).toEqual({ path: '/borrow', query: { amount: '500', months: '6' } })
    expect(buildHash('/save', { goal: 'uniform', by: '' })).toBe('#/save?goal=uniform')
    expect(parseHash('')).toEqual({ path: '/', query: {} })
  })
})

describe('cost ladder labels', async () => {
  const { extra } = await import('../src/components/CostLadder.jsx')
  it('says how much more or less than the union another lender costs', () => {
    expect(extra(39002)).toBe('+£390.02')
    expect(extra(-236)).toBe('£2.36 less')
    expect(extra(0)).toBe('+£0.00')
  })
})
