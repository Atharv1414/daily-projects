import { describe, expect, it, vi } from 'vitest'
import { DEMO_PASSWORD, readConfig } from '../server/config.js'
import { stripePayments } from '../server/payments.js'
import { BOWL, testServer } from './helpers.js'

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
    const { body } = await s.place({ items: [{ key: 'b1', qty: 2, each: 1, total: 1, bowl: { ...BOWL, toppings: ['tofu'] } }, { key: 'x-coffee', id: 'coffee', qty: 1, price: 0 }], total: 1 })
    expect((await s.send('GET', `/api/orders/${body.token}`)).body.total).toBe(2 * (800 + 300) + 320)
  })

  it('never shows internal ids, the phone number or payment references to customers', async () => {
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
    const { body } = await testServer().place({ name: ' ', phone: '123', time: '10:00', notes: 'x'.repeat(301) })
    expect(Object.keys(body.fields).sort()).toEqual(['name', 'notes', 'phone', 'time'])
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
  const session = { id: 'cs_1', url: 'https://checkout.stripe.com/c/1', payment_status: 'unpaid', status: 'open', payment_intent: 'pi_1' }
  function withStripe(overrides = {}) {
    const stripe = {
      checkout: { sessions: { create: vi.fn(async () => session), retrieve: vi.fn(async () => session), expire: vi.fn(async () => session), ...overrides } },
      refunds: { create: vi.fn(async () => ({})) },
      webhooks: { constructEvent: vi.fn((raw, sig) => { if (sig !== 'good') throw new Error('bad'); return JSON.parse(raw) }) },
    }
    const s = testServer({ payments: stripePayments({ key: 'sk_test_x', webhookSecret: 'whsec_x', publicUrl: 'http://localhost', live: false }, stripe) })
    const event = (type, object, sig = 'good') => s.send('POST', '/api/stripe/webhook', { type, data: { object } }, { 'stripe-signature': sig })
    return { ...s, stripe, event }
  }
  const idOf = (s) => s.stripe.checkout.sessions.create.mock.calls[0][0].client_reference_id

  it('sends the customer to Stripe with the real prices and a way back', async () => {
    const s = withStripe()
    const { body } = await s.place({ items: [{ key: 'b1', bowl: BOWL, qty: 2 }] })
    expect(body.url).toBe(session.url)
    const [sent] = s.stripe.checkout.sessions.create.mock.calls[0]
    expect(sent.line_items).toEqual([{ quantity: 2, price_data: { currency: 'gbp', unit_amount: 800, product_data: { name: 'Small bowl', description: 'Sumac tomatoes, Peas and green beans with tarragon and seeds' } } }])
    expect(sent.cancel_url).toBe(`http://localhost/checkout?back=${body.token}`)
  })

  it('marks the order paid once, however many times the webhook arrives', async () => {
    const s = withStripe()
    const { body } = await s.place()
    const paid = { client_reference_id: idOf(s), payment_status: 'paid', payment_intent: 'pi_1' }
    for (let i = 0; i < 3; i += 1) expect((await s.event('checkout.session.completed', paid)).status).toBe(200)
    expect((await s.send('GET', `/api/orders/${body.token}`)).body).toMatchObject({ status: 'paid', number: 1 })
  })

  it('ignores a webhook with a bad signature', async () => {
    const s = withStripe()
    const { body } = await s.place()
    expect((await s.event('checkout.session.completed', { client_reference_id: idOf(s), payment_status: 'paid' }, 'forged')).status).toBe(400)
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
    expect(s.stripe.refunds.create).toHaveBeenLastCalledWith({ payment_intent: 'pi_1' }, { idempotencyKey: `refund-${idOf(s)}` })
    expect((await cancel()).status).toBe(409)
    expect(s.stripe.refunds.create).toHaveBeenCalledTimes(2)
  })
})

describe('staff', () => {
  it('keeps everything behind the password', async () => {
    const s = testServer()
    for (const [method, path] of [['GET', '/board'], ['GET', '/menu'], ['POST', '/menu'], ['PATCH', '/menu/carrots'], ['PUT', '/paused'], ['POST', '/orders/x/status'], ['DELETE', '/session']]) {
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

describe('privacy', () => {
  it('wipes names, phones and notes 30 days after collection but keeps the sale', async () => {
    const s = testServer()
    const { body } = await s.place({ notes: 'No sesame' })
    await s.pay(body.token)
    s.clock.forward(30 * 24 * 60)
    s.orders.forgetOldDetails()
    expect(s.orders.byToken(body.token).name).toBe('Priya Shah')
    s.clock.forward(24 * 60)
    s.orders.forgetOldDetails()
    expect(s.orders.byToken(body.token)).toMatchObject({ name: '', phone: '', notes: '', total: 800 })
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

  it('refuses to start when a setting would be unsafe', () => {
    const start = (env) => () => readConfig(env)
    expect(start({ STRIPE_SECRET_KEY: 'sk_live_x' })).toThrow(/must not take real money/)
    expect(start({ NODE_ENV: 'production', STAFF_PASSWORD: 'short' })).toThrow(/at least 12/)
    expect(start({ SITE_STATUS: 'live', PUBLIC_URL: 'https://x.test', STAFF_PASSWORD: DEMO_PASSWORD })).toThrow(/demo password/)
    expect(start({ SITE_STATUS: 'live', STAFF_PASSWORD: 'a long new password' })).toThrow(/https/)
    expect(start({ NODE_ENV: 'production', STAFF_PASSWORD: 'long enough now', STRIPE_SECRET_KEY: 'sk_test_x' })).toThrow(/WEBHOOK/)
  })
})
