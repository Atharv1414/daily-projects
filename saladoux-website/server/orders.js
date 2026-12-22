import { randomBytes, randomUUID } from 'node:crypto'
import { isLine, MAX_QTY, orderLoad, priceBasket } from '../src/lib/basket.js'
import { addDays, londonParts } from '../src/lib/hours.js'
import { money } from '../src/lib/money.js'
import { ACTIVE, canMove, CHECK_EMAIL, checkoutProblems, NAME_MAX, NOTES_MAX } from '../src/lib/order.js'
import { collectionDays, hhmm } from '../src/lib/slots.js'
import { getSetting, setSetting, transaction } from './db.js'
import { readDetails } from './details.js'
import { Refusal } from './errors.js'
import { createLimit } from './limit.js'
import { readMenu } from './menu.js'

const MINUTE = 60_000
/** How long a collection time is kept for someone who is paying. */
export const HOLD_MS = 12 * MINUTE
/** Names, phone numbers, email addresses and notes are wiped this long after collection. */
export const KEEP_DETAILS_DAYS = 30
/** With no kitchen screen open for this long, the café is emailed about orders that are nearly due. */
const SCREEN_OFF_MS = 5 * MINUTE
/** Stripe cannot take a card payment smaller than this. */
const LEAST_TOTAL = 30

const IN_PROGRESS = 'Your order is already going through. Give it a moment.'
const HOLDS_A_PLACE = "('pending', 'paid', 'preparing', 'ready', 'collected')"

const read = (row) => (row ? { ...row, lines: JSON.parse(row.lines) } : null)
export const readOrder = (db, id) => read(db.prepare('SELECT * FROM orders WHERE id = ?').get(id))

/** Removes orders that were never paid for with real money, so a demo order is not waiting in the kitchen on the first real day. */
export const clearTestOrders = (db) => db.prepare("DELETE FROM orders WHERE payment_ref LIKE 'demo\\_%' ESCAPE '\\' OR payment_ref LIKE 'cs\\_test\\_%' ESCAPE '\\'").run().changes

const noEmails = { queue() {}, flush: async () => {}, alert: async () => {} }

/** All order rules live here. `now` is passed in so tests can choose the time. */
export function createOrders({ db, payments, outbox = noEmails, now = () => new Date(), log = console }) {
  const byId = (id) => readOrder(db, id)
  const byRequest = (requestId) => read(db.prepare('SELECT * FROM orders WHERE request_id = ?').get(requestId))
  const byToken = (token) => read(db.prepare('SELECT * FROM orders WHERE token = ?').get(String(token)))
  const byIntent = (intent) => (intent ? read(db.prepare('SELECT * FROM orders WHERE payment_intent = ?').get(intent)) : null)
  const today = () => londonParts(now()).date

  function days() {
    const rows = db
      .prepare(`SELECT collect_date || ' ' || collect_time AS slot, SUM(load) AS bowls FROM orders WHERE collect_date >= ? AND status IN ${HOLDS_A_PLACE} GROUP BY slot`)
      .all(today())
    return collectionDays(now(), Object.fromEntries(rows.map((r) => [r.slot, r.bowls])), readDetails(db))
  }

  /** Pausing lasts until the end of the day, so nobody can forget to start taking orders again. */
  const paused = () => getSetting(db, 'paused') === today()
  const pause = (on) => setSetting(db, 'paused', on ? today() : '')

  /** Checks an order and holds its collection time, all in one transaction so two people cannot take the last place. */
  function reserve(body) {
    return transaction(db, () => {
      if (byRequest(body.requestId)) throw new Refusal(409, IN_PROGRESS)
      if (paused()) throw new Refusal(409, 'Online orders are paused at the moment. Please order at the counter.')
      const items = Array.isArray(body.items) ? body.items.slice(0, 40) : []
      if (!items.length) throw new Refusal(422, 'Your order is empty.')
      if (!items.every(isLine)) throw new Refusal(422, `Choose between 1 and ${MAX_QTY} of each thing.`)
      const priced = priceBasket(readMenu(db), items)
      if (priced.problem) throw new Refusal(409, priced.problem)
      // The customer agreed to what was on their screen. If the menu has changed since, show them the change before they pay.
      if (body.total !== priced.total) throw new Refusal(409, `A price has just changed, so your order now comes to ${money(priced.total)}. Check it before you pay.`)
      if (String(body.allergens) !== String(priced.allergens)) throw new Refusal(409, 'The kitchen has just updated the allergens for something in your order. Check them before you pay.')
      if (priced.total < LEAST_TOTAL) throw new Refusal(422, `Online orders have to come to at least ${LEAST_TOTAL}p.`)
      const load = orderLoad(priced)
      const most = readDetails(db).bowlsPerTime
      if (load > most) throw new Refusal(422, `Online orders go up to ${most} ${most === 1 ? 'bowl' : 'bowls'}. For more, call the café and they’ll plan it with you.`)
      const fields = checkoutProblems(body, days(), load)
      if (Object.keys(fields).length) throw new Refusal(422, 'Please check your details.', fields)
      const id = randomUUID()
      const at = now().getTime()
      db.prepare(
        `INSERT INTO orders (id, token, request_id, status, collect_date, collect_time, load, name, phone, email, notes, lines, total, created_at, held_until)
         VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      ).run(
        id, randomBytes(16).toString('base64url'), body.requestId, body.date, body.time, load,
        String(body.name).trim().slice(0, NAME_MAX), String(body.phone).trim(), String(body.email).trim(), String(body.notes ?? '').trim().slice(0, NOTES_MAX),
        JSON.stringify(priced.lines.map(({ name, bowl, salads, toppings, qty, each, total, allergens }) => ({ name, bowl, salads, toppings, qty, each, total, allergens }))),
        priced.total, at, at + HOLD_MS,
      )
      return byId(id)
    })
  }

  /** Moves an order on, or returns false when it is not in a state that allows it. */
  function move(id, to, extra = {}) {
    const from = transaction(db, () => {
      const order = byId(id)
      if (!order || !canMove(order.status, to) || (to === 'paid' && order.refunded)) return null
      const set = { status: to, ...extra }
      if (to === 'paid') {
        set.paid_at = now().getTime()
        set.number = db.prepare('SELECT COALESCE(MAX(number), 0) + 1 AS n FROM orders WHERE collect_date = ?').get(order.collect_date).n
        outbox.queue(id, 'confirmed')
      }
      if (to === 'cancelled') outbox.queue(id, 'cancelled')
      const keys = Object.keys(set)
      db.prepare(`UPDATE orders SET ${keys.map((k) => `${k} = ?`).join(', ')} WHERE id = ?`).run(...Object.values(set), id)
      return order.status
    })
    if (!from) return false
    log.log(`order ${id}: ${from} to ${to}`)
    outbox.flush()
    return true
  }

  const markPaid = (id, intent = null) => move(id, 'paid', { payment_intent: intent })

  /** Starts an order and returns { token, url }. Sending the same requestId again returns the same order. */
  async function place(body) {
    if (typeof body.requestId !== 'string' || !/^[\w-]{16,64}$/.test(body.requestId)) throw new Refusal(400, 'Reload the page and try again.')
    const again = byRequest(body.requestId)
    if (again?.status === 'expired') throw new Refusal(409, 'That took too long, so your collection time was released. Please try again.')
    if (again && !again.payment_url) throw new Refusal(409, IN_PROGRESS)
    if (again) return { token: again.token, url: again.status === 'pending' ? again.payment_url : `/order/${again.token}` }
    const order = reserve(body)
    try {
      const { ref, url } = await payments.start(order)
      db.prepare('UPDATE orders SET payment_ref = ?, payment_url = ? WHERE id = ?').run(ref, url, order.id)
      return { token: order.token, url }
    } catch (error) {
      move(order.id, 'expired')
      if (error.code === 'email_invalid') throw new Refusal(422, 'Please check your details.', { email: CHECK_EMAIL }) // Stripe is stricter than we are
      outbox.alert('customers can’t pay', `A payment could not be started: ${error.message}\nThe customer was told that nothing was charged. If this carries on, check the Stripe key and status.stripe.com.`)
      throw new Refusal(502, 'We could not reach the payment service. Nothing was charged. Please try again.')
    }
  }

  /** Gives up a held time, unless it turns out to have been paid for. Throws if the provider cannot be asked. */
  async function release(order) {
    if (order.status !== 'pending') return
    if (!order.payment_ref || (await payments.close(order))) move(order.id, 'expired')
    else await reconcile(order)
  }

  async function releaseLapsed() {
    const lapsed = db.prepare("SELECT * FROM orders WHERE status = 'pending' AND held_until < ?").all(now().getTime()).map(read)
    for (const order of lapsed) {
      try {
        await release(order)
      } catch (error) {
        log.error('hold could not be released', order.id, error.message) // tried again on the next sweep
      }
    }
  }

  /** Asks the provider directly, in case its webhook is late or never arrives. */
  async function reconcile(order) {
    if (order.status !== 'pending' || !order.payment_ref) return order
    try {
      const { paid, intent } = await payments.check(order)
      if (paid) markPaid(order.id, intent)
    } catch (error) {
      log.error('payment could not be checked', order.id, error.message) // the page asks again in a few seconds
    }
    return byId(order.id)
  }
  const mayAsk = createLimit(1, 2000)
  /** The same for a customer's page, but at most every 2 seconds, so nobody can use one to flood the provider. */
  const refresh = (order) => (mayAsk(order.id) ? reconcile(order) : order)

  /** Staff cancel an order: the refund goes first, so an order is never marked refunded when it was not. */
  async function cancel(id) {
    const order = byId(id)
    if (!order || !canMove(order.status, 'cancelled')) throw new Refusal(409, 'That order can no longer be cancelled.')
    try {
      await payments.refund(order)
    } catch (error) {
      log.error('refund failed', order.id, error.message)
      throw new Refusal(502, 'The refund did not go through, so the order has not been cancelled. Try again, or refund it in Stripe.')
    }
    move(id, 'cancelled', { refunded: 1 })
    return byId(id)
  }

  /** Someone refunded an order in Stripe instead of here, so the kitchen must not make it. */
  function refundedInStripe({ intent, orderId }) {
    const order = byIntent(intent) ?? byId(orderId ?? '')
    if (!order) return
    db.prepare('UPDATE orders SET refunded = 1 WHERE id = ?').run(order.id)
    if (!move(order.id, 'cancelled')) move(order.id, 'expired') // refunded before we even heard it was paid
  }

  /** The bank turned a refund down after it was accepted. Only a person can sort that out. */
  function refundFailed(intent) {
    const order = byIntent(intent)
    if (!order) return
    db.prepare('UPDATE orders SET refunded = 0 WHERE id = ?').run(order.id)
    log.error('refund turned down by the bank', order.id)
    outbox.queue(order.id, 'refundFailed')
    outbox.flush()
  }

  let screenSeenAt = now().getTime()
  /** The kitchen screen calls this whenever it is open and showing. */
  const screenSeen = () => { screenSeenAt = now().getTime() }

  /** Emails the café about orders that are nearly due when no kitchen screen has been open to show them. */
  function warnUnseen() {
    if (now().getTime() - screenSeenAt < SCREEN_OFF_MS) return
    const { date, minutes } = londonParts(now())
    const due = db.prepare("SELECT id FROM orders WHERE status = 'paid' AND collect_date = ? AND collect_time <= ?").all(date, hhmm(minutes + readDetails(db).noticeMinutes))
    for (const { id } of due) outbox.queue(id, 'unseen')
  }

  /** What the kitchen screen has to draw attention to, whichever day or tab it is showing. */
  function alerts() {
    const { date, minutes } = londonParts(now())
    const one = (sql, ...values) => Object.values(db.prepare(sql).get(...values))[0]
    return {
      newest: one('SELECT COALESCE(MAX(paid_at), 0) FROM orders'),
      unstarted: one("SELECT COUNT(*) FROM orders WHERE status = 'paid' AND collect_date = ?", date),
      due: one("SELECT COUNT(*) FROM orders WHERE status = 'paid' AND collect_date = ? AND collect_time <= ?", date, hhmm(minutes + readDetails(db).noticeMinutes)),
      emailsStuck: one('SELECT COUNT(*) FROM emails JOIN orders ON orders.id = order_id WHERE sent_at IS NULL AND tries >= 3 AND collect_date >= ?', date) > 0,
    }
  }

  const forDate = (date) =>
    db.prepare("SELECT * FROM orders WHERE collect_date = ? AND status NOT IN ('pending', 'expired') ORDER BY collect_time, number").all(date).map(read)

  /** Paid orders per upcoming day, for the staff screen's day tabs. */
  const waiting = () =>
    db.prepare(`SELECT collect_date AS date, COUNT(*) AS count FROM orders WHERE collect_date >= ? AND status IN (${ACTIVE.map(() => '?').join(', ')}) GROUP BY collect_date ORDER BY collect_date`).all(today(), ...ACTIVE)

  function forgetOldDetails() {
    db.prepare("UPDATE orders SET name = '', phone = '', email = '', notes = '' WHERE collect_date < ? AND phone <> ''").run(addDays(today(), -KEEP_DETAILS_DAYS))
    db.prepare("DELETE FROM orders WHERE status = 'expired' AND created_at < ?").run(now().getTime() - 2 * 86_400_000)
  }

  return { byId, byToken, days, paused, pause, place, release, releaseLapsed, refresh, alerts, markPaid, move, cancel, refundedInStripe, refundFailed, screenSeen, warnUnseen, forDate, waiting, forgetOldDetails }
}

/** What a customer may see of an order: everything except internal ids, contact details and payment references. */
export const publicOrder = (o) => ({
  token: o.token, number: o.number, status: o.status, date: o.collect_date, time: o.collect_time,
  name: o.name, notes: o.notes, lines: o.lines, total: o.total, refunded: o.refunded === 1,
})

export const staffOrder = (o) => ({ ...publicOrder(o), id: o.id, phone: o.phone, paidAt: o.paid_at })
