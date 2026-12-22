import { describe, expect, it } from 'vitest'
import { platter, share } from '../src/art/arrange.js'
import { PIECE_NAMES } from '../src/art/produce.jsx'
import { RECIPES } from '../src/art/recipes.js'
import { EMPTY_BASKET, isLine, priceBasket, reduce } from '../src/lib/basket.js'
import { bowlPrice, bowlProblem, EMPTY_BOWL, nextSize, setSize, toggleSalad, toggleTopping } from '../src/lib/bowl.js'
import { CAFE, SEED_MENU } from '../src/lib/cafe.js'
import { hoursOn, inSentence, status, WEEK } from '../src/lib/hours.js'
import { launchChecks } from '../src/lib/launch.js'
import { sharedAllergens, sharedDiets } from '../src/lib/menu.js'
import { money } from '../src/lib/money.js'
import { canMove, checkoutProblems, STATUSES } from '../src/lib/order.js'
import { resolve } from '../src/lib/pages.js'
import { collectionDays, firstSlot, sayTime, slotsOn } from '../src/lib/slots.js'

const MENU = SEED_MENU.map((i) => ({ price: null, diet: [], allergens: null, status: 'on', ...i }))
const change = (id, changes) => MENU.map((i) => (i.id === id ? { ...i, ...changes } : i))
const at = (iso) => new Date(iso)

describe('bowls', () => {
  it('fill up to their size and no further', () => {
    let bowl = { ...EMPTY_BOWL, size: 'small' }
    for (const id of ['carrots', 'beetroot', 'sprout-slaw']) bowl = toggleSalad(MENU, bowl, id)
    expect(bowl.salads).toEqual(['carrots', 'beetroot'])
    expect(toggleSalad(MENU, bowl, 'carrots').salads).toEqual(['beetroot'])
    expect(setSize(MENU, { ...bowl, size: 'large' }, 'small').salads).toHaveLength(2)
    expect(nextSize(MENU, bowl).id).toBe('medium')
    expect(nextSize(MENU, { ...bowl, size: 'large' })).toBeNull()
  })
  it('cost the size plus toppings', () => {
    expect(bowlPrice(MENU, toggleTopping(toggleTopping(EMPTY_BOWL, 'tofu'), 'harissa-chicken'))).toBe(1050 + 300 + 350)
  })
  it('explain what is wrong in a sentence', () => {
    const bowl = { size: 'small', salads: ['carrots', 'beetroot'], toppings: [] }
    expect(bowlProblem(MENU, bowl)).toBeNull()
    expect(bowlProblem(MENU, { ...bowl, salads: [] })).toBe('Pick 2 more salads to fill your small bowl.')
    expect(bowlProblem(change('carrots', { status: 'sold-out' }), bowl)).toMatch(/has sold out/)
    expect(bowlProblem(MENU, { ...bowl, size: 'coffee' })).toBe('Choose a bowl size.')
  })
  it('carry a label only when everything in them does', () => {
    const items = (...ids) => ids.map((id) => MENU.find((i) => i.id === id))
    expect(sharedDiets(items('sumac-tomatoes', 'peas-beans'))).toEqual(['vegan', 'gluten-free'])
    expect(sharedDiets(items('sumac-tomatoes', 'harissa-chicken'))).toEqual(['gluten-free'])
    expect(sharedDiets(items('sumac-tomatoes', 'carrots'))).toEqual([])
  })
  it('never give a partial allergen list', () => {
    expect(sharedAllergens([{ allergens: ['nuts'] }, { allergens: ['milk', 'nuts'] }])).toEqual(['milk', 'nuts'])
    expect(sharedAllergens([{ allergens: ['nuts'] }, { allergens: null }])).toBeNull()
  })
})

describe('the basket', () => {
  const add = (state, ...actions) => actions.reduce(reduce, state)
  it('merges extras, limits quantities and removes at zero', () => {
    const b = add(EMPTY_BASKET, { type: 'addExtra', id: 'coffee' }, { type: 'addExtra', id: 'coffee' })
    expect(b.items).toEqual([{ key: 'x-coffee', id: 'coffee', qty: 2 }])
    expect(reduce(b, { type: 'setQty', key: 'x-coffee', qty: 99 }).items[0].qty).toBe(10)
    expect(reduce(b, { type: 'setQty', key: 'x-coffee', qty: 0 }).items).toEqual([])
  })
  it('flags things that sold out after they were added', () => {
    const { items } = add(EMPTY_BASKET, { type: 'addExtra', id: 'coffee' })
    expect(priceBasket(MENU, items)).toMatchObject({ total: 320, count: 1, bowls: 0, problem: null })
    expect(priceBasket(change('coffee', { status: 'sold-out' }), items).problem).toBe('Coffee has sold out.')
    expect(priceBasket([], items)).toMatchObject({ total: 0, problem: 'This is no longer on the menu.' })
  })
  it('spots lines of the wrong shape', () => {
    expect(isLine({ qty: 1, id: 'coffee' })).toBe(true)
    for (const bad of [null, {}, { qty: 1 }, { qty: 1.5, id: 'coffee' }, { qty: 1, bowl: { size: 'small' } }, { qty: 1, bowl: { size: 'small', salads: [1], toppings: [] } }]) expect(isLine(bad)).toBe(false)
  })
})

describe('Exeter time', () => {
  it('is right in winter, in summer and for visitors elsewhere', () => {
    expect(status(at('2027-01-05T11:00:00Z'))).toEqual({ open: true, label: 'Open until 3pm' })
    expect(status(at('2027-07-06T10:00:00Z')).open).toBe(true) // 11am BST
    expect(status(at('2027-07-06T14:00:00Z')).open).toBe(false) // 3pm BST
    expect(status(at('2027-01-05T14:45:00Z')).label).toBe('Closing soon: open until 3pm')
  })
  it('looks past closed days to the next opening', () => {
    expect(status(at('2027-01-05T09:00:00Z')).label).toBe('Closed. Opens today at 11am')
    expect(status(at('2027-01-09T16:00:00Z')).label).toBe('Closed. Opens Tuesday at 11am')
    expect(status(at('2026-12-24T16:00:00Z')).label).toBe('Closed. Opens Tuesday at 11am') // over Christmas
    expect(hoursOn('2026-12-25')).toBeNull()
    expect(Object.values(WEEK).filter(Boolean)).toHaveLength(5) // what HOURS_LINE says in words
  })
  it('says times and dates the way people do', () => {
    expect(['11:00', '12:15', '13:00', '14:45'].map(sayTime)).toEqual(['11am', '12.15pm', '1pm', '2.45pm'])
    expect(inSentence('2027-01-05', '2027-01-05')).toBe('today')
    expect(inSentence('2027-01-08', '2027-01-05')).toBe('on Friday 8 January')
    expect([money(800), money(1050)]).toEqual(['£8', '£10.50'])
  })
})

describe('collection times', () => {
  const now = at('2027-01-05T12:02:00Z')
  it('give the kitchen 20 minutes and stop before closing', () => {
    expect(slotsOn('2027-01-05', now)[0]).toBe('12:30')
    expect(slotsOn('2027-01-06', now)).toHaveLength(16)
    expect(slotsOn('2027-01-06', now).at(-1)).toBe('14:45')
    expect(slotsOn('2027-01-04', now)).toEqual([])
  })
  it('count what is left, and find the first with room', () => {
    const days = collectionDays(now, { '2027-01-05 12:30': 5 }, 6)
    expect(days[0].times[0]).toEqual({ time: '12:30', left: 1 })
    expect(firstSlot(days, 2)).toEqual({ date: '2027-01-05', time: '12:45' })
    expect(firstSlot([], 1)).toBeNull()
    expect(days.map((d) => d.date)).toEqual(['2027-01-05', '2027-01-06', '2027-01-07', '2027-01-08', '2027-01-09', '2027-01-12'])
  })
})

describe('checkout', () => {
  const days = [{ date: '2027-01-05', times: [{ time: '12:30', left: 2 }] }]
  const good = { date: '2027-01-05', time: '12:30', name: 'Priya', phone: '+44 7700 900456', notes: '' }
  it('accepts UK numbers however they are typed', () => {
    for (const phone of ['07700900456', '07700 900 456', '+447700900456', '(01392) 000000']) expect(checkoutProblems({ ...good, phone }, days), phone).toEqual({})
    for (const phone of ['', '12345', 'call me', '+1 202 555 0100']) expect(checkoutProblems({ ...good, phone }, days).phone, phone).toBeTruthy()
  })
  it('checks there is room for the whole order', () => {
    expect(checkoutProblems(good, days, 3).time).toBe('Only 2 more bowls fit at that time. Choose another.')
  })
  it('never lets a finished order move again', () => {
    for (const to of STATUSES) for (const from of ['collected', 'cancelled']) expect(canMove(from, to)).toBe(false)
  })
})

describe('going live', () => {
  const ready = {
    cafe: { ...CAFE, phone: '01392 000000', legalName: 'A Company Ltd', email: 'a@b.test', policiesConfirmed: true, closuresConfirmed: true },
    menu: MENU.map((i) => ({ ...i, allergens: [], priceConfirmed: true })),
    env: { livePayments: true },
  }
  const open = (changes) => launchChecks({ ...ready, ...changes }).filter((c) => !c.done).map((c) => c.id)
  it('needs everything the café has not confirmed', () => {
    expect(launchChecks({ cafe: CAFE, menu: MENU, env: {} }).every((c) => !c.done)).toBe(true)
    expect(open()).toEqual([])
  })
  it('is stopped by a single dish without allergens, unless it is off the menu', () => {
    const one = (status) => ready.menu.map((i) => (i.id === 'carrots' ? { ...i, allergens: null, status } : i))
    expect(open({ menu: one('on') })).toEqual(['allergens'])
    expect(open({ menu: one('off') })).toEqual([])
  })
  it('still uses a placeholder phone number, so the demo reaches nobody', () => {
    expect(open({ cafe: { ...ready.cafe, phone: CAFE.phone } })).toEqual(['phone'])
  })
})

describe('pages and pictures', () => {
  it('match addresses to pages', () => {
    expect(resolve('/order/abc')).toMatchObject({ page: { id: 'status' }, params: { token: 'abc' } })
    expect(resolve('/menu/').page.id).toBe('menu')
    for (const path of ['/order/', '/order/a/b', '/nope']) expect(['build', 'missing']).toContain(resolve(path).page.id)
  })
  it('have a recipe for every salad and topping, using only pieces that exist', () => {
    for (const { id } of MENU.filter((i) => ['salad', 'topping'].includes(i.kind))) expect(RECIPES[id], id).toBeDefined()
    for (const { pieces } of Object.values(RECIPES)) for (const [name] of pieces) expect(PIECE_NAMES).toContain(name)
  })
  it('draw the same dish every time, and something for a dish added later', () => {
    expect(platter('carrots', 98, 62)).toEqual(platter('carrots', 98, 62))
    expect(share('fennel-1a2b', 0, 3, 96).pieces.length).toBeGreaterThan(5)
  })
})
