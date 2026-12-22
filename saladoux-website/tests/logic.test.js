import { describe, expect, it } from 'vitest'
import { platter, share } from '../src/art/arrange.js'
import { PIECE_NAMES } from '../src/art/produce.jsx'
import { RECIPES } from '../src/art/recipes.js'
import { EMPTY_BASKET, isLine, priceBasket, reduce } from '../src/lib/basket.js'
import { bowlPrice, bowlProblem, EMPTY_BOWL, nextSize, setSize, toggleSalad, toggleTopping } from '../src/lib/bowl.js'
import { SAMPLE_DETAILS, SEED_MENU } from '../src/lib/cafe.js'
import { businessLines, detailsProblems } from '../src/lib/details.js'
import { hoursOn, inSentence, status, WEEK } from '../src/lib/hours.js'
import { launchChecks } from '../src/lib/launch.js'
import { sharedAllergens, sharedDiets } from '../src/lib/menu.js'
import { money } from '../src/lib/money.js'
import { canMove, checkoutProblems, isEmail, STATUSES } from '../src/lib/order.js'
import { resolve } from '../src/lib/pages.js'
import { collectionDays, firstSlot, sayTime, slotsOn } from '../src/lib/slots.js'

const MENU = SEED_MENU.map((i) => ({ price: null, diet: [], allergens: null, status: 'on', ...i }))
const change = (id, changes) => MENU.map((i) => (i.id === id ? { ...i, ...changes } : i))
const at = (iso) => new Date(iso)
const CLOSED = SAMPLE_DETAILS.closures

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
    expect(status(at('2027-01-05T11:00:00Z'), CLOSED)).toEqual({ open: true, label: 'Open until 3pm' })
    expect(status(at('2027-07-06T10:00:00Z'), CLOSED).open).toBe(true) // 11am BST
    expect(status(at('2027-07-06T14:00:00Z'), CLOSED).open).toBe(false) // 3pm BST
    expect(status(at('2027-01-05T14:45:00Z'), CLOSED).label).toBe('Closing soon: open until 3pm')
  })
  it('looks past closed days to the next opening', () => {
    expect(status(at('2027-01-05T09:00:00Z'), CLOSED).label).toBe('Closed. Opens today at 11am')
    expect(status(at('2027-01-09T16:00:00Z'), CLOSED).label).toBe('Closed. Opens Tuesday at 11am')
    expect(status(at('2026-12-24T16:00:00Z'), CLOSED).label).toBe('Closed. Opens Tuesday at 11am') // over Christmas
    expect(hoursOn('2026-12-25', CLOSED)).toBeNull()
    expect(hoursOn('2026-12-29', CLOSED)).toEqual([660, 900])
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
  const rules = { ...SAMPLE_DETAILS, closures: [] }
  it('give the kitchen its notice and stop before closing', () => {
    expect(slotsOn('2027-01-05', now, rules)[0]).toBe('12:30')
    expect(slotsOn('2027-01-05', now, { ...rules, noticeMinutes: 45 })[0]).toBe('13:00')
    expect(slotsOn('2027-01-06', now, rules)).toHaveLength(16)
    expect(slotsOn('2027-01-06', now, rules).at(-1)).toBe('14:45')
    expect(slotsOn('2027-01-04', now, rules)).toEqual([])
  })
  it('follow the limits and closing dates the café sets', () => {
    const days = collectionDays(now, {}, { ...rules, bowlsPerTime: 2, daysAhead: 3, closures: [{ from: '2027-01-06', to: '2027-01-07', reason: 'Holiday' }] })
    expect(days.map((d) => d.date)).toEqual(['2027-01-05', '2027-01-08'])
    expect(days[0].times[0].left).toBe(2)
  })
  it('count what is left, and find the first with room', () => {
    const days = collectionDays(now, { '2027-01-05 12:30': 5 }, rules)
    expect(days[0].times[0]).toEqual({ time: '12:30', left: 1 })
    expect(firstSlot(days, 2)).toEqual({ date: '2027-01-05', time: '12:45' })
    expect(firstSlot([], 1)).toBeNull()
    expect(days.map((d) => d.date)).toEqual(['2027-01-05', '2027-01-06', '2027-01-07', '2027-01-08', '2027-01-09', '2027-01-12'])
  })
})

describe('checkout', () => {
  const days = [{ date: '2027-01-05', times: [{ time: '12:30', left: 2 }] }]
  const good = { date: '2027-01-05', time: '12:30', name: 'Priya', email: 'priya@example.com', phone: '+44 7700 900456', notes: '' }
  it('accepts UK numbers however they are typed', () => {
    for (const phone of ['07700900456', '07700 900 456', '+447700900456', '(01392) 000000']) expect(checkoutProblems({ ...good, phone }, days), phone).toEqual({})
    for (const phone of ['', '12345', 'call me', '+1 202 555 0100']) expect(checkoutProblems({ ...good, phone }, days).phone, phone).toBeTruthy()
  })
  it('catches slips in an email address, and anything that is more than one', () => {
    for (const email of ['a@b.co', 'priya.shah+lunch@mail.example.co.uk', ' priya@example.com ', 'o’neil@example.ie', 'jörg@bücher.de']) expect(isEmail(email), email).toBe(true)
    for (const email of ['', 'priya', 'priya@example', 'priya@example..com', 'priya @example.com', '@example.com', 'a@b.com, c@d.com', 'a@b.com;c@d.com', 'Priya <a@b.com>', '"a"@b.com', 'a@b@c.com', 'a@b.com\nBcc: c@d.com', `${'a'.repeat(250)}@b.com`]) expect(isEmail(email), email).toBe(false)
  })
  it('checks there is room for the whole order', () => {
    expect(checkoutProblems(good, days, 3).time).toBe('Only 2 more bowls fit at that time. Choose another.')
  })
  it('never lets a finished order move again', () => {
    for (const to of STATUSES) for (const from of ['collected', 'cancelled']) expect(canMove(from, to)).toBe(false)
  })
})

describe('going live', () => {
  const details = { ...SAMPLE_DETAILS, phone: '01392 000000', legalName: 'A Company Ltd', email: 'a@b.test', limitsConfirmed: true, closuresConfirmed: true, policiesAgreed: '2027-01-05' }
  const ready = { details, menu: MENU.map((i) => ({ ...i, allergens: [], priceConfirmed: true })), env: { livePayments: true, mail: true } }
  const open = (changes) => launchChecks({ ...ready, ...changes }).filter((c) => !c.done).map((c) => c.id)
  it('needs everything the café has not confirmed', () => {
    expect(launchChecks({ details: SAMPLE_DETAILS, menu: MENU, env: {} }).every((c) => !c.done)).toBe(true)
    expect(open()).toEqual([])
  })
  it('is stopped by a single dish without allergens, unless it is off the menu', () => {
    const one = (status) => ready.menu.map((i) => (i.id === 'carrots' ? { ...i, allergens: null, status } : i))
    expect(open({ menu: one('on') })).toEqual(['allergens'])
    expect(open({ menu: one('off') })).toEqual([])
  })
  it('is stopped by the made-up phone number, however it is typed', () => {
    for (const phone of [SAMPLE_DETAILS.phone, '+44 7700 900123']) expect(open({ details: { ...details, phone } })).toEqual(['contact'])
  })
})

describe('the café’s own details', () => {
  const problems = (changes, options) => Object.keys(detailsProblems({ ...SAMPLE_DETAILS, ...changes }, options))
  it('can be left for later until the site is live', () => {
    expect(problems({})).toEqual([])
    expect(problems({}, { live: true })).toEqual(['phone', 'email', 'legalName'])
  })
  it('are checked one by one', () => {
    expect(problems({ phone: '12', email: 'x', companyNumber: '123', vatNumber: 'GB1', bowlsPerTime: 0, noticeMinutes: 2.5, daysAhead: null })).toEqual(['phone', 'email', 'companyNumber', 'registeredOffice', 'vatNumber', 'bowlsPerTime', 'noticeMinutes', 'daysAhead'])
    for (const c of [{ from: '2027-02-30', to: '2027-03-01', reason: 'Holiday' }, { from: '2027-03-02', to: '2027-03-01', reason: 'Holiday' }, { from: '2027-03-01', to: '2027-03-01', reason: ' ' }, {}, null]) expect(problems({ closures: [c] }), JSON.stringify(c)).toEqual(['closures'])
  })
  it('say what a company has to show, and nothing for a sole trader', () => {
    expect(businessLines(SAMPLE_DETAILS)).toEqual([])
    expect(businessLines({ companyNumber: 'SC123456', registeredOffice: '1 High Street, Glasgow', vatNumber: '123456789' })).toEqual(['Registered in Scotland, company number SC123456. Registered office: 1 High Street, Glasgow.', 'VAT number 123456789.'])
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
