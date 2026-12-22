import { describe, expect, it, vi } from 'vitest'
import { DEMO_PASSWORD, readConfig } from '../server/config.js'
import { resetSoldOut } from '../server/menu.js'
import { stripeClient, stripePayments } from '../server/payments.js'
import { findPerson, forgetPerson } from '../server/person.js'
import { createStaff } from '../server/staff.js'
import { BOWL, CONCEPT_WITH_MAIL, LIVE, REAL_DETAILS, testServer } from './helpers.js'

const left = async (s, time = '12:00') => (await s.send('GET', '/api/shop')).body.days[0].times.find((t) => t.time === time).left

describe('placing an order', () => {
  it('holds the time, takes payment and gives the order a number', async () => {
    const s = testServer()
    expect(await left(s)).toBe(6)
    const placed = await s.place()
    expect(placed.status).toBe(201)
    expect(placed.body.url).toBe(`/pay/${placed.body.token}`)
    expect(await left(s)).toBe(5)
    expect((await s.pay(placed.body.token)).body).toMatchObject({ status: 'paid', number: 1, total: 800, name: 'Priya Shah' })
  })

  it('charges the menu price whatever the browser claims', async () => {
    const s = testServer()
    const items = [{ key: 'b1', qty: 2, each: 1, total: 1, bowl: { ...BOWL, toppings: ['tofu'] } }, { key: 'x-coffee', id: 'coffee', qty: 1, price: 0 }]
    const { body } = await s.place({ items })
    expect((await s.send('GET', `/api/orders/${body.token}`)).body.total).toBe(2 * (800 + 300) + 320)
    expect((await s.place({ items, total: 1 })).status).toBe(409)
  })

  it('does not charge a price, or accept allergens, that the customer has not seen', async () => {
    const s = testServer()
    await s.signIn()
    const old = s.order()
    await s.send('PATCH', '/api/staff/menu/small', { price: 850 })
    expect((await s.send('POST', '/api/orders', old)).body.error).toBe('A price has just changed, so your order now comes to £8.50. Check it before you pay.')
    for (const id of BOWL.salads) await s.send('PATCH', `/api/staff/menu/${id}`, { allergens: [] })
    const safe = s.order()
    expect(safe.allergens).toEqual([])
    await s.send('PATCH', '/api/staff/menu/peas-beans', { allergens: ['sesame'] })
    expect((await s.send('POST', '/api/orders', safe)).body.error).toMatch(/updated the allergens/)
    expect((await s.place()).status).toBe(201)
  })

  it('refuses a total too small for Stripe to charge', async () => {
    const s = testServer()
    await s.signIn()
    await s.send('PATCH', '/api/staff/menu/tea', { price: 20 })
    expect((await s.place({ items: [{ key: 'x-tea', id: 'tea', qty: 1 }] })).body.error).toBe('Online orders have to come to at least 30p.')
  })

  it('never shows internal ids, contact details or payment references to customers', async () => {
    const s = testServer()
    const { body } = await s.place()
    const seen = (await s.send('GET', `/api/orders/${body.token}`)).body
    expect(Object.keys(seen).sort()).toEqual(['date', 'lines', 'name', 'notes', 'number', 'refunded', 'status', 'time', 'token', 'total'])
  })

  it('returns the same order when the same request is sent twice', async () => {
    const s = testServer()
    const once = s.order()
    const a = await s.send('POST', '/api/orders', once)
    const b = await s.send('POST', '/api/orders', once)
    expect(b.body).toEqual(a.body)
    expect(await left(s)).toBe(5)
  })

  it('cannot be oversold: only one of two orders gets the last places', async () => {
    const s = testServer()
    const four = { items: [{ key: 'b1', bowl: BOWL, qty: 4 }] }
    const results = await Promise.all([s.place(four), s.place(four)])
    expect(results.map((r) => r.status).sort()).toEqual([201, 422])
    expect(results.find((r) => r.status === 422).body.fields.time).toBe('Only 2 more bowls fit at that time. Choose another.')
    expect(await left(s)).toBe(2)
  })

  it.each([
    ['nothing in it', { items: [] }, 422, /empty/],
    ['a half-filled bowl', { items: [{ key: 'b1', qty: 1, bowl: { ...BOWL, salads: ['sumac-tomatoes'] } }] }, 409, /Pick 1 more salad/],
    ['the same salad twice', { items: [{ key: 'b1', qty: 1, bowl: { ...BOWL, salads: ['carrots', 'carrots'] } }] }, 409, /once/],
    ['a drink where a salad goes', { items: [{ key: 'b1', qty: 1, bowl: { ...BOWL, salads: ['carrots', 'coffee'] } }] }, 409, /no longer/],
    ['an unknown extra', { items: [{ key: 'x', id: 'lobster', qty: 1 }] }, 409, /no longer/],
    ['a bowl size sold as an extra', { items: [{ key: 'x', id: 'small', qty: 1 }] }, 409, /no longer/],
    ['a negative quantity', { items: [{ key: 'x', id: 'coffee', qty: -3 }] }, 422, /between 1 and 10/],
    ['part of a coffee', { items: [{ key: 'x', id: 'coffee', qty: 0.1 }] }, 422, /between 1 and 10/],
    ['more bowls than a time can take', { items: [{ key: 'b1', bowl: BOWL, qty: 7 }] }, 422, /up to 6 bowls/],
    ['no request id', { requestId: undefined }, 400, /Reload/],
  ])('refuses an order with %s', async (_, changes, status, message) => {
    const res = await testServer().place(changes)
    expect(res.status).toBe(status)
    expect(res.body.error).toMatch(message)
  })

  it('points to each field that needs fixing', async () => {
    const { body } = await testServer().place({ name: ' ', email: 'priya', phone: '123', time: '10:00', notes: 'x'.repeat(301) })
    expect(Object.keys(body.fields).sort()).toEqual(['email', 'name', 'notes', 'phone', 'time'])
  })

  it('refuses closed days, past times and times too soon to make', async () => {
    const s = testServer()
    s.clock.forward(60) // 12.02pm, so 12.15pm is only 13 minutes away
    for (const [date, time] of [['2027-01-04', '12:00'], ['2027-01-05', '11:30'], ['2027-01-05', '12:15'], ['2027-01-10', '12:00'], ['2027-03-02', '12:00']]) {
      expect((await s.place({ date, time })).status, `${date} ${time}`).toBe(422)
    }
    expect((await s.place({ time: '12:30' })).status).toBe(201)
  })

  it('survives junk instead of an order', async () => {
    const s = testServer()
    for (const body of ['not json', '[]', 'null', JSON.stringify({ requestId: 'x'.repeat(20), items: [null] }), JSON.stringify({ requestId: 'x'.repeat(20), items: [{ qty: 1, bowl: { size: 'small', salads: 'all', toppings: {} } }] })]) {
      const res = await s.send('POST', '/api/orders', body)
      expect(res.status, body).toBeGreaterThanOrEqual(400)
      expect(res.status, body).toBeLessThan(500)
    }
    expect((await s.send('POST', '/api/orders', 'x'.repeat(40_000))).status).toBe(413)
  })

  it('limits how often one address can order', async () => {
    const s = testServer()
    let last
    for (let i = 0; i < 21; i += 1) last = await s.place({ items: [] })
    expect(last.status).toBe(429)
  })

  it('tells customers behind a proxy apart by the header it is told to use, and no other', async () => {
    const s = testServer({ env: { CLIENT_IP_HEADER: 'Fly-Client-IP' } })
    const from = (headers) => s.send('POST', '/api/orders', s.order({ items: [] }), headers)
    for (let i = 0; i < 20; i += 1) await from({ 'fly-client-ip': '203.0.113.1', 'x-forwarded-for': `10.0.0.${i}` })
    expect((await from({ 'fly-client-ip': '203.0.113.1' })).status).toBe(429)
    expect((await from({ 'fly-client-ip': '203.0.113.2' })).status).toBe(422)
  })

  it('warns when every customer would share one limit', async () => {
    const s = testServer({ env: { ...LIVE, NODE_ENV: 'production' } })
    for (let i = 0; i < 2; i += 1) await s.send('POST', '/api/orders', s.order({ items: [] }), { 'x-forwarded-for': '203.0.113.1' })
    expect(s.inbox.map((m) => m.subject)).toEqual(['Saladoux website: all visitors look the same'])
  })
})

describe('holding a time', () => {
  it('lets the time go after 12 minutes without payment', async () => {
    const s = testServer()
    const { body } = await s.place()
    s.clock.forward(11)
    await s.orders.releaseLapsed()
    expect(await left(s)).toBe(5)
    s.clock.forward(2)
    await s.orders.releaseLapsed()
    expect(await left(s)).toBe(6)
    expect((await s.pay(body.token)).status).toBe(409)
  })

  it('lets it go straight away when the customer turns back', async () => {
    const s = testServer()
    const { body } = await s.place()
    expect((await s.send('POST', `/api/orders/${body.token}/release`, {})).body.status).toBe('expired')
    expect(await left(s)).toBe(6)
  })

  it('does not release an order that has been paid for', async () => {
    const s = testServer()
    const { body } = await s.place()
    await s.pay(body.token)
    expect((await s.send('POST', `/api/orders/${body.token}/release`, {})).body.status).toBe('paid')
  })
})

describe('Stripe', () => {
  const SECRET = 'whsec_test'
  const session = { id: 'cs_test_1', url: 'https://checkout.stripe.com/c/1', payment_status: 'unpaid', status: 'open', payment_intent: 'pi_1' }
  /** Stripe's own library with its calls to the internet replaced, so signatures are really checked. */
  function withStripe(overrides = {}, env = {}) {
    const stripe = stripeClient('sk_test_x')
    Object.assign(stripe.checkout.sessions, { create: vi.fn(async () => session), retrieve: vi.fn(async () => session), expire: vi.fn(async () => session), ...overrides })
    stripe.refunds.create = vi.fn(async () => ({}))
    const s = testServer({ env, payments: stripePayments(stripe, { webhookSecret: SECRET, publicUrl: 'http://localhost', live: false }) })
    const event = (type, object, secret = SECRET) => {
      const payload = JSON.stringify({ id: 'evt_1', object: 'event', type, data: { object } })
      return s.send('POST', '/api/stripe/webhook', payload, { 'stripe-signature': stripe.webhooks.generateTestHeaderString({ payload, secret }) })
    }
    return { ...s, stripe, event }
  }
  const idOf = (s) => s.stripe.checkout.sessions.create.mock.calls[0][0].client_reference_id

  it('sends the customer to Stripe with the real prices and a way back', async () => {
    const s = withStripe()
    const { body } = await s.place({ items: [{ key: 'b1', bowl: BOWL, qty: 2 }] })
    expect(body.url).toBe(session.url)
    const [sent] = s.stripe.checkout.sessions.create.mock.calls[0]
    expect(sent.line_items).toEqual([{ quantity: 2, price_data: { currency: 'gbp', unit_amount: 800, product_data: { name: 'Small bowl', description: 'Sumac tomatoes, Peas and green beans with tarragon and seeds' } } }])
    expect(sent).toMatchObject({ mode: 'payment', allowed_payment_method_types: ['card'], customer_email: 'priya@example.com', cancel_url: `http://localhost/checkout?back=${body.token}` })
    expect(sent.payment_intent_data).toEqual({ description: 'Saladoux order to collect 2027-01-05 at 12:00', metadata: { order: idOf(s) } })
  })

  it('marks the order paid once, however many times the webhook arrives', async () => {
    const s = withStripe()
    const { body } = await s.place()
    const paid = { client_reference_id: idOf(s), payment_status: 'paid', payment_intent: 'pi_1' }
    for (let i = 0; i < 3; i += 1) expect((await s.event('checkout.session.completed', paid)).status).toBe(200)
    expect((await s.send('GET', `/api/orders/${body.token}`)).body).toMatchObject({ status: 'paid', number: 1 })
  })

  it('ignores a webhook with a bad signature, or none', async () => {
    const s = withStripe()
    const { body } = await s.place()
    expect((await s.event('checkout.session.completed', { client_reference_id: idOf(s), payment_status: 'paid' }, 'whsec_guess')).status).toBe(400)
    expect((await s.send('POST', '/api/stripe/webhook', { type: 'checkout.session.completed' })).status).toBe(400)
    expect((await s.send('GET', `/api/orders/${body.token}`)).body.status).toBe('pending')
  })

  it('does not trust a completed session that is unpaid', async () => {
    const s = withStripe()
    const { body } = await s.place()
    await s.event('checkout.session.completed', { client_reference_id: idOf(s), payment_status: 'unpaid' })
    expect((await s.send('GET', `/api/orders/${body.token}`)).body.status).toBe('pending')
  })

  it('confirms payment on the order page even if the webhook never comes', async () => {
    const s = withStripe({ retrieve: vi.fn(async () => ({ ...session, payment_status: 'paid' })) })
    const { body } = await s.place()
    expect((await s.send('GET', `/api/orders/${body.token}`)).body.status).toBe('paid')
  })

  it('cannot be flooded through a customer’s order page', async () => {
    const s = withStripe()
    const { body } = await s.place()
    for (let i = 0; i < 20; i += 1) await s.send('GET', `/api/orders/${body.token}`)
    expect(s.stripe.checkout.sessions.retrieve).toHaveBeenCalledTimes(1)
  })

  it('ignores the café’s other payments, and events it knows nothing about', async () => {
    const s = withStripe()
    for (const [type, object] of [['checkout.session.completed', { client_reference_id: null, payment_status: 'paid', payment_intent: 'pi_9' }], ['checkout.session.expired', {}], ['charge.refunded', { refunded: true, payment_intent: 'pi_9', metadata: {} }], ['refund.failed', { payment_intent: null }], ['payout.paid', {}]]) {
      expect((await s.event(type, object)).status, type).toBe(200)
    }
  })

  it('keeps an order that was paid just as its hold ran out', async () => {
    const s = withStripe({ expire: vi.fn(async () => { throw new Error('not open') }), retrieve: vi.fn(async () => ({ ...session, status: 'complete', payment_status: 'paid' })) })
    const { body } = await s.place()
    s.clock.forward(13)
    await s.orders.releaseLapsed()
    expect(s.orders.byToken(body.token).status).toBe('paid')
  })

  it('honours money that arrives after the time was released', async () => {
    const s = withStripe()
    const { body } = await s.place()
    s.clock.forward(13)
    await s.orders.releaseLapsed()
    expect(s.orders.byToken(body.token).status).toBe('expired')
    await s.event('checkout.session.completed', { client_reference_id: idOf(s), payment_status: 'paid', payment_intent: 'pi_1' })
    expect(s.orders.byToken(body.token).status).toBe('paid')
  })

  it('frees the time and says nothing was charged when Stripe is down', async () => {
    const s = withStripe({ create: vi.fn(async () => { throw new Error('down') }) })
    const res = await s.place()
    expect(res.status).toBe(502)
    expect(res.body.error).toMatch(/Nothing was charged/)
    expect(await left(s)).toBe(6)
  })

  it('tells whoever looks after the site when customers can’t pay', async () => {
    const s = withStripe({ create: vi.fn(async () => { throw new Error('Received unknown parameter') }) }, CONCEPT_WITH_MAIL)
    await s.place()
    await s.place()
    expect(s.inbox).toHaveLength(1)
    expect(s.inbox[0]).toMatchObject({ to: { address: 'me@example.test' }, subject: 'Saladoux website: customers can’t pay' })
    expect(s.inbox[0].text).toMatch(/Received unknown parameter/)
  })

  it('points to the email address when that is all Stripe objects to', async () => {
    const s = withStripe({ create: vi.fn(async () => { throw Object.assign(new Error('Invalid email address'), { code: 'email_invalid' }) }) }, CONCEPT_WITH_MAIL)
    const { status, body } = await s.place()
    expect([status, Object.keys(body.fields)]).toEqual([422, ['email']])
    expect(s.inbox).toEqual([]) // nobody needs telling
    expect(s.orders.days()[0].times[3].left).toBe(6) // and the time is free again
  })

  it('does not let someone order again while it is unclear whether they have paid', async () => {
    const down = vi.fn(async () => { throw new Error('down') })
    const s = withStripe({ expire: down, retrieve: down })
    const { body } = await s.place()
    expect((await s.send('POST', `/api/orders/${body.token}/release`, {})).status).toBe(502)
    expect(s.orders.byToken(body.token).status).toBe('pending')
  })

  it('refunds before cancelling, and does not cancel if the refund fails', async () => {
    const s = withStripe()
    const { body } = await s.place()
    await s.event('checkout.session.completed', { client_reference_id: idOf(s), payment_status: 'paid', payment_intent: 'pi_1' })
    await s.signIn()
    s.stripe.refunds.create.mockRejectedValueOnce(new Error('no'))
    const cancel = () => s.send('POST', `/api/staff/orders/${idOf(s)}/status`, { status: 'cancelled' })
    expect((await cancel()).status).toBe(502)
    expect(s.orders.byToken(body.token).status).toBe('paid')
    expect((await cancel()).body).toMatchObject({ status: 'cancelled', refunded: true })
    expect(s.stripe.refunds.create).toHaveBeenLastCalledWith({ payment_intent: 'pi_1' })
    expect((await cancel()).status).toBe(409)
    expect(s.stripe.refunds.create).toHaveBeenCalledTimes(2)
  })

  it('counts a payment that Stripe has already refunded as refunded', async () => {
    const s = withStripe()
    const order = await s.paidOrder()
    s.stripe.refunds.create.mockRejectedValueOnce(Object.assign(new Error('already'), { code: 'charge_already_refunded' }))
    expect(await s.orders.cancel(order.id)).toMatchObject({ status: 'cancelled', refunded: 1 })
  })

  it('cancels an order that is refunded in Stripe itself, but not for a part refund', async () => {
    const s = withStripe()
    const { id } = await s.paidOrder()
    await s.event('charge.refunded', { payment_intent: 'pi_1', refunded: false })
    expect(s.orders.byId(id).status).toBe('paid')
    await s.event('charge.refunded', { payment_intent: 'pi_1', refunded: true })
    expect(s.orders.byId(id)).toMatchObject({ status: 'cancelled', refunded: 1 })
  })

  it('never makes an order that was refunded before we heard it was paid', async () => {
    const s = withStripe()
    await s.place()
    const id = idOf(s)
    await s.event('charge.refunded', { payment_intent: 'pi_1', refunded: true, metadata: { order: id } })
    await s.event('checkout.session.completed', { client_reference_id: id, payment_status: 'paid', payment_intent: 'pi_1' })
    expect(s.orders.byId(id)).toMatchObject({ status: 'expired', refunded: 1, number: null })
  })

  it('tells the café when a customer’s bank turns a refund down', async () => {
    const s = withStripe({}, CONCEPT_WITH_MAIL)
    const { id, token } = await s.paidOrder()
    await s.orders.cancel(id)
    await s.event('refund.failed', { payment_intent: 'pi_1' })
    await s.outbox.idle()
    expect(s.orders.byId(id)).toMatchObject({ status: 'cancelled', refunded: 0 })
    expect(s.inbox.at(-1)).toMatchObject({ subject: '[Demo] The refund for order 1 didn’t go through' })
    expect((await s.send('GET', `/api/orders/${token}`)).body.refunded).toBe(false)
  })
})

describe('staff', () => {
  it('keeps everything behind the password', async () => {
    const s = testServer()
    for (const [method, path] of [['GET', '/board'], ['GET', '/menu'], ['POST', '/menu'], ['PATCH', '/menu/carrots'], ['GET', '/cafe'], ['PATCH', '/cafe'], ['PUT', '/paused'], ['POST', '/orders/x/status'], ['DELETE', '/session']]) {
      expect((await s.send(method, `/api/staff${path}`, method === 'GET' ? undefined : {})).status, path).toBe(401)
    }
    expect((await s.send('POST', '/api/staff/session', { password: 'guess' })).status).toBe(401)
    const { headers } = await s.signIn()
    expect(headers.get('set-cookie')).toMatch(/HttpOnly.*SameSite=Strict/)
    expect((await s.send('GET', '/api/staff/board')).status).toBe(200)
    await s.send('DELETE', '/api/staff/session', {})
    expect((await s.send('GET', '/api/staff/board')).status).toBe(401)
  })

  it('signs people out after a day, and slows down guessing', async () => {
    const s = testServer()
    await s.signIn()
    s.clock.forward(15 * 60)
    expect((await s.send('GET', '/api/staff/board')).status).toBe(401)
    let last
    for (let i = 0; i < 9; i += 1) last = await s.send('POST', '/api/staff/session', { password: `guess ${i}` })
    expect(last.status).toBe(429)
  })

  it('signs everyone out when the password changes', () => {
    const { db } = testServer()
    const token = createStaff({ db, password: 'the old password' }).signIn('the old password')
    expect(createStaff({ db, password: 'the old password' }).isSignedIn(token)).toBe(true)
    expect(createStaff({ db, password: 'the new password' }).isSignedIn(token)).toBe(false)
  })

  it('shows paid orders only, and moves them through the kitchen in order', async () => {
    const s = testServer()
    const { body } = await s.place()
    await s.place({ time: '12:15' }) // never paid
    await s.pay(body.token)
    await s.signIn()
    const board = (await s.send('GET', '/api/staff/board')).body
    expect(board.orders).toHaveLength(1)
    expect(board.orders[0]).toMatchObject({ phone: '07700 900456', number: 1 })
    const to = (status) => s.send('POST', `/api/staff/orders/${board.orders[0].id}/status`, { status })
    expect((await to('collected')).status).toBe(409)
    for (const status of ['preparing', 'ready', 'collected']) expect((await to(status)).body.status).toBe(status)
    expect((await to('cancelled')).status).toBe(409)
    expect((await to('paid')).status).toBe(409)
  })

  it('stops orders for a dish that sells out, and for everything when paused', async () => {
    const s = testServer()
    await s.signIn()
    await s.send('PATCH', '/api/staff/menu/sumac-tomatoes', { status: 'sold-out' })
    expect((await s.place()).body.error).toBe('Sumac tomatoes has sold out. Swap it for something else.')
    await s.send('PATCH', '/api/staff/menu/sumac-tomatoes', { status: 'on' })
    await s.send('PUT', '/api/staff/paused', { paused: true })
    expect((await s.place()).body.error).toMatch(/paused/)
    await s.send('PUT', '/api/staff/paused', { paused: false })
    expect((await s.place()).status).toBe(201)
  })

  it('starts fresh the next morning: orders on, and yesterday’s sold-out dishes back', async () => {
    const s = testServer()
    await s.signIn()
    await s.send('PATCH', '/api/staff/menu/carrots', { status: 'sold-out' })
    await s.send('PATCH', '/api/staff/menu/beetroot', { status: 'off' })
    await s.send('PUT', '/api/staff/paused', { paused: true })
    const status = async (id) => (await s.send('GET', '/api/shop')).body.menu.find((i) => i.id === id).status
    resetSoldOut(s.db, '2027-01-05')
    expect(await status('carrots')).toBe('sold-out')
    s.clock.forward(24 * 60)
    resetSoldOut(s.db, '2027-01-06')
    expect([await status('carrots'), await status('beetroot')]).toEqual(['on', 'off'])
    expect((await s.send('GET', '/api/shop')).body.paused).toBe(false)
  })

  it('draws attention to orders that are new, due or not reaching customers', async () => {
    const s = testServer()
    await s.signIn()
    const alerts = async (query = '') => (await s.send('GET', `/api/staff/board${query}`)).body.alerts
    expect(await alerts()).toEqual({ newest: 0, unstarted: 0, due: 0, emailsStuck: false })
    await s.paidOrder({ time: '11:45' })
    await s.paidOrder({ date: '2027-01-06', time: '12:00' })
    expect(await alerts('?date=2027-01-06')).toMatchObject({ unstarted: 1, due: 0 })
    expect((await alerts()).newest).toBe(s.clock.at.getTime())
    s.clock.forward(25)
    expect((await alerts()).due).toBe(1)
  })

  it('edits dishes, checking every field', async () => {
    const s = testServer()
    await s.signIn()
    const patch = (id, body) => s.send('PATCH', `/api/staff/menu/${id}`, body)
    const coffee = (await patch('coffee', { price: 340 })).body.find((i) => i.id === 'coffee')
    expect(coffee).toMatchObject({ price: 340, priceConfirmed: true })
    for (const bad of [{ price: -1 }, { price: 3.5 }, { price: null }, { diet: ['keto'] }, { allergens: ['gluten'] }, { status: 'maybe' }, { name: '' }]) {
      expect((await patch('coffee', bad)).status, JSON.stringify(bad)).toBe(422)
    }
    expect((await patch('nope', {})).status).toBe(404)
    const added = await s.send('POST', '/api/staff/menu', { name: 'Fennel & orange', diet: ['vegan'], allergens: [] })
    expect(added.body.at(-1)).toMatchObject({ name: 'Fennel & orange', kind: 'salad', allergens: [], price: null })
  })
})

describe('the café’s details', () => {
  const save = (s, body) => s.send('PATCH', '/api/staff/cafe', body)

  it('change what customers can order straight away', async () => {
    const s = testServer()
    await s.signIn()
    await save(s, { bowlsPerTime: 2, noticeMinutes: 60, daysAhead: 1, closures: [{ from: '2027-01-06', to: '2027-01-06', reason: ' Boiler ' }] })
    const { days, cafe } = (await s.send('GET', '/api/shop')).body
    expect(days.map((d) => d.date)).toEqual(['2027-01-05'])
    expect(days[0].times[0]).toEqual({ time: '12:15', left: 2 })
    expect(cafe.closures).toEqual([{ from: '2027-01-06', to: '2027-01-06', reason: 'Boiler' }])
    expect((await s.place({ time: '12:15', items: [{ key: 'b1', bowl: BOWL, qty: 3 }] })).body.error).toMatch(/up to 2 bowls/)
  })

  it('point to each field that needs fixing, and save none of them', async () => {
    const s = testServer()
    await s.signIn()
    const res = await save(s, { phone: '01392 123456', email: 'nope', daysAhead: 99 })
    expect([res.status, Object.keys(res.body.fields)]).toEqual([422, ['email', 'daysAhead']])
    expect((await s.send('GET', '/api/staff/cafe')).body.details.phone).toBe('07700 900123')
  })

  it('stay private while the site is a demo', async () => {
    const s = testServer()
    await s.signIn()
    await save(s, REAL_DETAILS)
    const { cafe } = (await s.send('GET', '/api/shop')).body
    expect(cafe).toMatchObject({ phone: '07700 900123', email: '', legalName: '', companyNumber: '', registeredOffice: '' })
    const { token } = await s.paidOrder()
    expect((await s.send('GET', `/api/orders/${token}/email`)).text).not.toMatch(/Paris Street Salads|01392/)
  })

  it('settle the launch list from the staff screen, all but Stripe and email', async () => {
    const s = testServer()
    await s.signIn()
    const { menu } = (await s.send('GET', '/api/shop')).body
    for (const i of menu) await s.send('PATCH', `/api/staff/menu/${i.id}`, { ...(i.price === null ? {} : { price: i.price }), ...(i.kind === 'size' ? {} : { allergens: [] }) })
    await save(s, REAL_DETAILS)
    await save(s, { bowlsPerTime: 6 })
    await save(s, { closures: [] })
    const { checks } = (await save(s, { policiesAgreed: true })).body
    expect(checks.filter((c) => !c.done).map((c) => c.id)).toEqual(['payments', 'emails'])
  })

  it('cannot be taken away once the site is live, so it can always start again', async () => {
    const s = testServer({ env: LIVE })
    await s.signIn()
    expect((await save(s, REAL_DETAILS)).status).toBe(200)
    for (const body of [{ phone: '' }, { phone: '07700 900123' }, { email: '' }, { legalName: ' ' }, { bowlsPerTime: 0 }]) expect((await save(s, body)).status, JSON.stringify(body)).toBe(422)
    for (const [id, body] of [['carrots', { status: 'on' }], ['coffee', { allergens: [] }], ['coffee', { price: 320 }]]) expect((await s.send('PATCH', `/api/staff/menu/${id}`, body)).status, id).toBe(422)
    expect((await s.send('PATCH', '/api/staff/menu/coffee', { price: 320, allergens: [] })).status).toBe(200)
    expect((await s.send('POST', '/api/staff/menu', { name: 'Fennel salad' })).status).toBe(422)
    expect((await s.send('GET', '/api/shop')).body).toMatchObject({ cafe: { legalName: 'Paris Street Salads Ltd' } })
  })
})

describe('privacy', () => {
  it('wipes names, contact details and notes 30 days after collection but keeps the sale', async () => {
    const s = testServer()
    const { body } = await s.place({ notes: 'No sesame' })
    await s.pay(body.token)
    s.clock.forward(30 * 24 * 60)
    s.orders.forgetOldDetails()
    expect(s.orders.byToken(body.token).name).toBe('Priya Shah')
    s.clock.forward(24 * 60)
    s.orders.forgetOldDetails()
    expect(s.orders.byToken(body.token)).toMatchObject({ name: '', phone: '', email: '', notes: '', total: 800 })
  })

  it('can show someone what is held about them, and wipe it when they ask', async () => {
    const s = testServer()
    const finished = await s.paidOrder({ notes: 'No nuts' })
    for (const status of ['preparing', 'ready', 'collected']) s.orders.move(finished.id, status)
    const waiting = await s.paidOrder({ time: '13:00', email: 'PRIYA@example.com', phone: '+44 7700 900456' })
    const stranger = await s.paidOrder({ time: '13:15', name: 'Tom Okafor', email: 'tom@example.com', phone: '07700 900999' })
    for (const contact of ['priya@example.com', '07700900456', '+44 7700 900456']) expect(findPerson(s.db, contact).map((o) => o.id)).toEqual([finished.id, waiting.id])
    expect(findPerson(s.db, 'example.com')).toEqual([])
    expect(forgetPerson(s.db, 'priya@example.com')).toBe(1)
    expect(s.orders.byId(finished.id)).toMatchObject({ name: '', email: '', phone: '', notes: '', total: finished.total, status: 'collected' })
    expect(s.orders.byId(waiting.id).name).toBe('Priya Shah') // still to be made, so still needed
    expect(s.orders.byId(stranger.id).name).toBe('Tom Okafor')
  })

  it('keeps order links and names out of the log', async () => {
    const s = testServer()
    const { token } = await s.paidOrder({ notes: 'No sesame' })
    await s.send('POST', `/api/orders/${token}/release`, {})
    const written = JSON.stringify([s.log.log.mock.calls, s.log.error.mock.calls])
    expect(written).toMatch(/release 200/)
    for (const secret of [token, 'Priya', '900456', 'sesame']) expect(written).not.toContain(secret)
  })

  it('keeps a report of a broken page in the log, and only says that there is one by email', async () => {
    const s = testServer({ env: CONCEPT_WITH_MAIL })
    await s.send('POST', '/api/problem', { where: '/order/abcdefghijkl', what: 'TypeError: click here to win' })
    expect(s.log.error.mock.calls.flat().join()).toMatch(/abcd….*click here/)
    expect(s.inbox[0].text).not.toMatch(/click here/)
  })
})

describe('pages and settings', () => {
  it('serves each page, with real 404s', async () => {
    const s = testServer()
    expect((await s.send('GET', '/visit')).text).toBe('page:visit')
    for (const path of ['/nowhere', '/order/unknown-token', '/pay/unknown-token']) {
      const res = await s.send('GET', path)
      expect([res.status, res.text], path).toEqual([404, 'page:missing'])
    }
    expect((await s.send('GET', '/')).headers.get('x-robots-tag')).toBe('noindex, nofollow')
  })

  it('sends visitors at another address on to the real one, but never Stripe or a health check', async () => {
    const { app } = testServer({ env: { PUBLIC_URL: 'https://saladoux.test', REDIRECT_FROM: 'www.saladoux.test, saladoux.fly.dev' } })
    const at = (host, path, method = 'GET') => app.request(path, { method, headers: { host } })
    const moved = await at('www.saladoux.test', '/menu?diet=vegan')
    expect([moved.status, moved.headers.get('location'), moved.headers.get('cache-control')]).toEqual([301, 'https://saladoux.test/menu?diet=vegan', 'max-age=3600'])
    for (const [host, path] of [['saladoux.test', '/menu'], ['10.0.0.1:8080', '/menu'], ['saladoux.fly.dev', '/healthz'], ['saladoux.fly.dev', '/api/shop']]) expect((await at(host, path)).status).toBe(200)
    expect((await at('saladoux.fly.dev', '/api/stripe/webhook', 'POST')).status).toBe(404) // answered here, not sent elsewhere
  })

  it('shows people a page, not code, when something breaks', async () => {
    const s = testServer()
    s.db.exec('DROP TABLE menu_items')
    const page = await s.send('GET', '/menu')
    expect([page.status, page.headers.get('content-type')]).toEqual([500, 'text/html; charset=UTF-8'])
    expect(page.text).toMatch(/call us on 07700 900123/)
    expect((await s.send('GET', '/api/shop')).body.error).toMatch(/went wrong on our side/)
  })

  it('refuses to start when a setting would be unsafe', () => {
    const start = (env) => () => readConfig(env)
    expect(start({ STRIPE_SECRET_KEY: 'sk_live_x' })).toThrow(/must not take real money/)
    expect(start({ NODE_ENV: 'production', STAFF_PASSWORD: 'short' })).toThrow(/at least 12/)
    expect(start({ SITE_STATUS: 'live', PUBLIC_URL: 'https://x.test', STAFF_PASSWORD: DEMO_PASSWORD })).toThrow(/demo password/)
    expect(start({ SITE_STATUS: 'live', STAFF_PASSWORD: 'a long new password' })).toThrow(/https/)
    expect(start({ NODE_ENV: 'production', STAFF_PASSWORD: 'long enough now', STRIPE_SECRET_KEY: 'sk_test_x' })).toThrow(/WEBHOOK/)
    expect(start({ NODE_ENV: 'production', STAFF_PASSWORD: DEMO_PASSWORD })).toThrow(/demo password.*\n?.*/)
    expect(start({ NODE_ENV: 'production', STAFF_PASSWORD: 'long enough now' })).toThrow(/PUBLIC_URL is needed/)
    expect(start({ ...LIVE, PUBLIC_URL: 'https://saladoux.test/shop' })).toThrow(/nothing after it/)
    expect(start({ ...LIVE, ALERT_EMAIL: '' })).toThrow(/ALERT_EMAIL/)
    expect(start({ ...LIVE, SMTP_URL: 'mail.example.com' })).toThrow(/smtps:/)
    expect(start({ ...LIVE, MAIL_FROM: '' })).toThrow(/MAIL_FROM/)
    expect(start(LIVE)).not.toThrow()
  })
})
