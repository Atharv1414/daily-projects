import { vi } from 'vitest'
import { createApp } from '../server/app.js'
import { readConfig } from '../server/config.js'
import { openDatabase } from '../server/db.js'
import { publicDetails } from '../server/details.js'
import { readMenu } from '../server/menu.js'
import { createOrders } from '../server/orders.js'
import { createOutbox } from '../server/outbox.js'
import { demoPayments } from '../server/payments.js'
import { createStaff } from '../server/staff.js'
import { priceBasket } from '../src/lib/basket.js'

/** Tuesday 5 January 2027, 11.02am in Exeter: open, with every collection time still ahead. */
export const TUESDAY = new Date('2027-01-05T11:02:00Z')
export const BOWL = { size: 'small', salads: ['sumac-tomatoes', 'peas-beans'], toppings: [] }
export const quiet = { error() {}, log() {} }

const MAIL = { SMTP_URL: 'smtp://mail.test', MAIL_FROM: 'orders@saladoux.test', ALERT_EMAIL: 'me@example.test' }
/** Settings for a site that has gone live. */
export const LIVE = { ...MAIL, SITE_STATUS: 'live', PUBLIC_URL: 'https://saladoux.test', STAFF_PASSWORD: 'a long new password' }
export const CONCEPT_WITH_MAIL = MAIL

/** What the café fills in before going live. */
export const REAL_DETAILS = { phone: '01392 123456', email: 'hello@saladoux.test', legalName: 'Paris Street Salads Ltd', companyNumber: '01234567', registeredOffice: '27 Paris Street, Exeter EX1 2JB' }

/** The whole server on an in-memory database, with a clock the test can move and a mail server that keeps what it is given. */
export function testServer({ payments = demoPayments, env = {}, db = openDatabase(':memory:') } = {}) {
  const clock = { at: TUESDAY, forward(minutes) { this.at = new Date(this.at.getTime() + minutes * 60_000) } }
  const now = () => clock.at
  const config = readConfig(env)
  const log = { error: vi.fn(), log: vi.fn() }
  const inbox = []
  const transport = { sendMail: vi.fn(async (mail) => { inbox.push(mail) }) }
  const outbox = createOutbox({
    db, now, log, live: config.live, from: config.mailFrom, alertEmail: config.alertEmail, publicUrl: config.publicUrl,
    transport: config.smtpUrl ? transport : null, details: () => publicDetails(db, config.live),
  })
  const orders = createOrders({ db, payments, outbox, now, log })
  const staff = createStaff({ db, password: config.staffPassword, now: () => clock.at.getTime() })
  const pages = { renderPage: async ({ page }) => `page:${page.id}`, renderStaff: async () => 'staff' }
  const app = createApp({ config, db, orders, payments, outbox, staff, now, log, ...pages })

  let cookie = ''
  let requests = 0
  const send = async (method, path, body, headers = {}) => {
    const res = await app.request(path, {
      method,
      headers: { ...(method === 'GET' ? {} : { 'content-type': 'application/json' }), ...(cookie ? { cookie } : {}), ...headers },
      body: body === undefined ? undefined : typeof body === 'string' ? body : JSON.stringify(body),
    })
    return { status: res.status, headers: res.headers, body: await res.clone().json().catch(() => null), text: await res.text() }
  }
  /** An order as the checkout page would send it, with the total and allergens that page had shown. */
  const order = (changes = {}) => {
    requests += 1
    const items = changes.items ?? [{ key: 'b1', bowl: BOWL, qty: 1 }]
    const { total, allergens } = priceBasket(readMenu(db), items)
    return { requestId: `request-number-${requests}`, date: '2027-01-05', time: '12:00', name: 'Priya Shah', email: 'priya@example.com', phone: '07700 900456', notes: '', items, total, allergens, ...changes }
  }
  const place = (changes) => send('POST', '/api/orders', order(changes))
  const pay = (token) => send('POST', `/api/orders/${token}/demo-payment`, {})
  const signIn = async () => {
    const res = await send('POST', '/api/staff/session', { password: config.staffPassword })
    cookie = res.headers.get('set-cookie').split(';')[0]
    return res
  }
  /** Places and pays for an order, and returns it as the server holds it. */
  const paidOrder = async (changes) => {
    const { body } = await place(changes)
    orders.markPaid(orders.byToken(body.token).id, 'pi_1')
    await outbox.idle()
    return orders.byToken(body.token)
  }
  return { app, db, orders, outbox, clock, inbox, transport, log, send, order, place, pay, paidOrder, signIn }
}
