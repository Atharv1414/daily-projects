import { createApp } from '../server/app.js'
import { readConfig } from '../server/config.js'
import { openDatabase } from '../server/db.js'
import { createOrders } from '../server/orders.js'
import { demoPayments } from '../server/payments.js'
import { createStaff } from '../server/staff.js'

/** Tuesday 5 January 2027, 11.02am in Exeter: open, with every collection time still ahead. */
export const TUESDAY = new Date('2027-01-05T11:02:00Z')
export const BOWL = { size: 'small', salads: ['sumac-tomatoes', 'peas-beans'], toppings: [] }
const quiet = { error() {}, log() {} }

/** The whole server on an in-memory database, with a clock the test can move. */
export function testServer({ payments = demoPayments, env = {} } = {}) {
  const clock = { at: TUESDAY, forward(minutes) { this.at = new Date(this.at.getTime() + minutes * 60_000) } }
  const now = () => clock.at
  const config = readConfig(env)
  const db = openDatabase(':memory:')
  const orders = createOrders({ db, payments, now, log: quiet })
  const staff = createStaff({ db, password: config.staffPassword, now: () => clock.at.getTime() })
  const pages = { renderPage: async ({ page }) => `page:${page.id}`, renderStaff: async () => 'staff' }
  const app = createApp({ config, db, orders, payments, staff, now, log: quiet, ...pages })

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
  const order = (changes = {}) => {
    requests += 1
    return { requestId: `test-request-${String(requests).padStart(6, '0')}`, items: [{ key: 'b1', bowl: BOWL, qty: 1 }], date: '2027-01-05', time: '12:00', name: 'Priya Shah', phone: '07700 900456', notes: '', ...changes }
  }
  const place = (changes) => send('POST', '/api/orders', order(changes))
  const pay = (token) => send('POST', `/api/orders/${token}/demo-payment`, {})
  const signIn = async () => {
    const res = await send('POST', '/api/staff/session', { password: config.staffPassword })
    cookie = res.headers.get('set-cookie').split(';')[0]
    return res
  }
  return { app, db, orders, clock, send, order, place, pay, signIn }
}
