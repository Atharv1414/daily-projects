import { describe, expect, it } from 'vitest'
import { EMPTY, longDate, preorderMessage, reduce, totals, validateCheckout } from '../src/lib/basket.js'
import { bowlDiets, bowlPrice, describeBowl, EMPTY_BOWL, setSize, suits, toggleIn, toggleSalad, validateBowl } from '../src/lib/bowl.js'
import { pieces, speckles, wedge } from '../src/lib/bowlArt.js'
import { CAFE, DRINKS, PROTEINS, SALADS, SIDES, SIZES, UNOFFICIAL } from '../src/lib/cafe.js'
import { clock, hoursOn, londonParts, status } from '../src/lib/hours.js'
import { money } from '../src/lib/money.js'
import { planPrice, schedule, validatePlan } from '../src/lib/plans.js'
import { pickupDays, slotsOn } from '../src/lib/slots.js'

const bowl3 = { ...EMPTY_BOWL, salads: ['sumac-tomatoes', 'peas-beans', 'squash-orzo'] }
const FRI_NOON = new Date('2026-12-18T12:07:00Z')

describe('facts confirmed by Saladoux', () => {
  it('keeps the address and services', () => {
    expect(CAFE).toMatchObject({ street: '27 Paris Street', postcode: 'EX1 2JB', services: ['Dine-in', 'Takeaway'], tagline: 'Mediterranean Kitchen' })
  })

  it('uses placeholder contact details, so no order can reach the real café', () => {
    expect(CAFE.phone).toMatch(/^07700 900\d{3}$/)
    expect(CAFE.whatsapp).toBe('https://wa.me/447700900123')
    expect(UNOFFICIAL).toBe(true)
  })
  it('opens Tuesday to Saturday, 11am to 3pm', () => {
    expect(hoursOn('2026-12-21')).toBeNull() // Monday
    for (const d of ['2026-12-22', '2026-12-23', '2026-12-24', '2026-12-19']) expect(hoursOn(d), d).toEqual([660, 900])
    expect(hoursOn('2026-12-20')).toBeNull() // Sunday
  })
  it('sells bowls of 2, 3 or 5 salads, as on the counter chalkboard', () => {
    expect(SIZES.map((s) => [s.name, s.salads])).toEqual([['Small', 2], ['Medium', 3], ['Large', 5]])
  })
  it('uses the labels from the menu post', () => {
    const tagged = (id) => SALADS.find((s) => s.id === id).diet
    expect(tagged('sumac-tomatoes')).toEqual(['vegan', 'gluten-free'])
    expect(tagged('cous-cous')).toEqual(['vegan'])
    expect(tagged('leeks-feta')).toEqual(['gluten-free'])
    expect(tagged('carrots')).toEqual([])
  })
})

describe('menu data', () => {
  it('has unique ids and real prices everywhere', () => {
    const all = [...SALADS, ...PROTEINS, ...SIDES, ...DRINKS]
    expect(new Set(all.map((x) => x.id)).size).toBe(all.length)
    for (const x of [...PROTEINS, ...SIDES, ...DRINKS]) expect(Number.isInteger(x.price) && x.price > 0, x.id).toBe(true)
    for (const s of SALADS) expect(s.colour, s.id).toMatch(/^#[0-9a-f]{6}$/)
  })
})

describe('bowls', () => {
  it('only counts the labels a dish actually carries', () => {
    expect(suits(SALADS[1], 'vegan')).toBe(true)
    expect(suits(SALADS[0], 'vegan')).toBe(false)
    expect(suits({}, '')).toBe(true)
  })
  it('stops at the size limit and trims when the size shrinks', () => {
    let b = EMPTY_BOWL
    for (const s of SALADS.slice(0, 6)) b = toggleSalad(b, s.id)
    expect(b.salads).toHaveLength(3)
    b = toggleSalad(b, b.salads[0])
    expect(b.salads).toHaveLength(2)
    expect(setSize(bowl3, 'small').salads).toEqual(bowl3.salads.slice(0, 2))
    expect(setSize(bowl3, 'large').salads).toEqual(bowl3.salads)
  })
  it('prices a bowl with extras', () => {
    const b = toggleIn(toggleIn(bowl3, 'proteins', 'harissa-chicken'), 'sides', 'pitta')
    expect(bowlPrice(bowl3)).toBe(1050)
    expect(bowlPrice(b)).toBe(1050 + 350 + 250)
    expect(toggleIn(b, 'proteins', 'harissa-chicken').proteins).toEqual([])
  })
  it('works out the labels the whole bowl carries', () => {
    expect(bowlDiets(bowl3)).toEqual(['vegan'])
    expect(bowlDiets({ ...bowl3, salads: ['sumac-tomatoes', 'peas-beans'] })).toEqual(['vegan', 'gluten-free'])
    expect(bowlDiets(toggleIn(bowl3, 'proteins', 'harissa-chicken'))).toEqual([])
    expect(bowlDiets(EMPTY_BOWL)).toEqual([])
  })
  it('explains what is missing', () => {
    expect(validateBowl(EMPTY_BOWL)).toEqual(['Pick 3 more salads for a medium bowl.'])
    expect(validateBowl({ ...bowl3, salads: bowl3.salads.slice(0, 2) })).toEqual(['Pick 1 more salad for a medium bowl.'])
    expect(validateBowl(bowl3)).toEqual([])
    expect(validateBowl({ ...bowl3, size: 'huge' })).toEqual(['Choose a bowl size.'])
  })
  it('describes a bowl in words', () => {
    expect(describeBowl(toggleIn(bowl3, 'proteins', 'tofu'))).toBe(
      'sumac tomatoes; peas and green beans with tarragon and seeds; squash and kale orzo with pumpkin seeds; with tofu',
    )
  })
})

describe('drawing the bowl', () => {
  it('draws closed wedges and a full circle for one salad', () => {
    expect(wedge(0, 4)).toMatch(/^M .* A 72 72 0 0 1 .* Z$/)
    expect(wedge(0, 1)).toContain('a 72 72')
  })
  it('keeps speckles and toppings inside the bowl, the same every time', () => {
    for (const p of [...speckles('cous-cous', 2, 5), ...pieces('chicken', 0)]) {
      expect(Math.hypot(p.x - 100, p.y - 100)).toBeLessThan(72)
    }
    expect(speckles('beetroot', 1, 4)).toEqual(speckles('beetroot', 1, 4))
  })
})

describe('opening hours', () => {
  it('reads Exeter time, including summer time', () => {
    expect(londonParts(new Date('2027-07-01T10:30:00Z'))).toEqual({ date: '2027-07-01', weekday: 4, minutes: 690 })
  })
  it('says when it opens and closes', () => {
    expect(status(FRI_NOON)).toEqual({ open: true, label: 'Open until 3pm' })
    expect(status(new Date('2026-12-18T14:45:00Z')).label).toBe('Closing soon: open until 3pm')
    expect(status(new Date('2026-12-18T09:00:00Z')).label).toBe('Closed. Opens today at 11am')
    expect(status(new Date('2026-12-19T16:00:00Z')).label).toBe('Closed. Opens Tuesday 22 December at 11am')
  })
  it('skips the sample bank-holiday closures', () => {
    expect(hoursOn('2026-12-25')).toBeNull()
    expect(status(new Date('2026-12-24T16:00:00Z')).label).toBe('Closed. Opens Tuesday 29 December at 11am')
  })
  it('formats times', () => {
    expect(clock(660)).toBe('11am')
    expect(clock(810)).toBe('1.30pm')
  })
})

describe('pre-order days and times', () => {
  it('gives same-day times from 20 minutes ahead, ending 15 minutes before closing', () => {
    const slots = slotsOn('2026-12-18', FRI_NOON)
    expect(slots[0]).toBe('12:30')
    expect(slots.at(-1)).toBe('14:45')
    expect(slotsOn('2026-12-19', FRI_NOON)[0]).toBe('11:00')
    expect(slotsOn('2026-12-17', FRI_NOON)).toEqual([])
  })
  it('lists the open days in the next week', () => {
    expect(pickupDays(FRI_NOON).map((d) => d.date)).toEqual(['2026-12-18', '2026-12-19', '2026-12-22', '2026-12-23', '2026-12-24'])
    expect(pickupDays(new Date('2026-12-18T15:30:00Z'))[0].date).toBe('2026-12-19')
  })
})

describe('lunch plans', () => {
  it('prices plans with a discount for longer ones', () => {
    expect(planPrice('three', 2)).toMatchObject({ full: 5700, total: 5700, saving: 0, lunches: 6 })
    expect(planPrice('five', 4)).toMatchObject({ full: 18000, total: 17100, saving: 900, perLunch: 855 })
    expect(() => planPrice('seven', 4)).toThrow()
  })
  it('starts two days ahead on a chosen day and skips closed days', () => {
    const dates = schedule('2026-12-18', [2, 4, 6], 2).map((d) => d.date)
    expect(dates).toEqual(['2026-12-22', '2026-12-24', '2026-12-29', '2026-12-31', '2027-01-02', '2027-01-05'])
  })
  it('moves a skipped week to the end without losing lunches', () => {
    const dates = schedule('2027-01-08', [2, 4], 2, [1]).map((d) => d.date)
    expect(dates).toEqual(['2027-01-19', '2027-01-21', '2027-01-26', '2027-01-28'])
  })
  it('needs the right number of days', () => {
    expect(validatePlan({ plan: 'three', days: [2, 3] })).toEqual(['Choose 3 days for your lunches (2 chosen).'])
    expect(validatePlan({ plan: 'three', days: [2, 3, 6] })).toEqual([])
    expect(schedule('2026-12-18', [], 2)).toEqual([])
  })
})

describe('order', () => {
  it('adds bowls separately and merges extras', () => {
    let s = reduce(EMPTY, { type: 'addBowl', bowl: bowl3 })
    s = reduce(s, { type: 'addBowl', bowl: bowl3 })
    s = reduce(s, { type: 'addExtra', id: 'pitta' })
    s = reduce(s, { type: 'addExtra', id: 'pitta' })
    s = reduce(s, { type: 'addExtra', id: 'caviar' })
    expect(s.items.map((i) => [i.key, i.qty])).toEqual([['b1', 1], ['b2', 1], ['x:pitta', 2]])
    expect(totals(s)).toMatchObject({ total: 1050 * 2 + 500, count: 4, needsSlot: true, hasPlan: false })
    s = reduce(s, { type: 'setQty', key: 'x:pitta', qty: 0 })
    expect(s.items).toHaveLength(2)
    expect(reduce(s, { type: 'nonsense' })).toBe(s)
    expect(reduce(s, { type: 'clear' })).toEqual(EMPTY)
  })
  it('keeps one plan, which needs no collection time', () => {
    let s = reduce(EMPTY, { type: 'setPlan', plan: 'three', weeks: 2, days: [2, 4, 6], dates: ['2026-12-22'] })
    s = reduce(s, { type: 'setPlan', plan: 'five', weeks: 4, days: [2, 3, 4, 5, 6], dates: ['2026-12-22'] })
    expect(s.items).toHaveLength(1)
    expect(totals(s)).toMatchObject({ total: 17100, needsSlot: false, hasPlan: true })
  })
  it('checks the pre-order details', () => {
    const s = reduce(EMPTY, { type: 'addExtra', id: 'coffee' })
    const days = pickupDays(FRI_NOON)
    const good = { name: 'Sam', phone: '07700 900123', day: '2026-12-19', slot: '12:30', notes: '' }
    expect(validateCheckout(good, s, days)).toEqual({})
    expect(Object.keys(validateCheckout({}, s, days)).sort()).toEqual(['day', 'name', 'phone'])
    expect(validateCheckout({ ...good, slot: '09:00' }, s, days)).toEqual({ slot: 'Choose a collection time.' })
    expect(validateCheckout(good, s, [])).toHaveProperty('day')
  })
  it('writes the WhatsApp pre-order message', () => {
    let s = reduce(EMPTY, { type: 'addBowl', bowl: toggleIn(bowl3, 'proteins', 'harissa-chicken') })
    s = reduce(s, { type: 'addExtra', id: 'coffee' })
    const msg = preorderMessage({ name: ' Sam Rowe ', phone: '07700 900123', day: '2026-12-22', slot: '12:30', notes: 'No nuts please' }, s)
    expect(msg.split('\n')).toEqual([
      "Hello Saladoux! I'd like to pre-order, please.",
      '',
      '• 1 × Medium bowl: sumac tomatoes; peas and green beans with tarragon and seeds; squash and kale orzo with pumpkin seeds; with harissa roasted chicken thighs (£14)',
      '• 1 × Coffee (£3.20)',
      '',
      'Total: £17.20',
      'Collection: Tuesday 22 December at 12:30',
      'Name: Sam Rowe',
      'Phone: 07700 900123',
      'Notes: No nuts please',
    ])
  })
  it('formats money and dates', () => {
    expect(money(1050)).toBe('£10.50')
    expect(money(900)).toBe('£9')
    expect(longDate('2026-11-10')).toBe('Tuesday 10 November')
  })
})
