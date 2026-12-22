import { randomBytes, randomUUID } from 'node:crypto'
import { isLine, MAX_QTY, orderLoad, priceBasket } from '../src/lib/basket.js'
import { addDays, londonParts } from '../src/lib/hours.js'
import { ACTIVE, canMove, checkoutProblems, NAME_MAX, NOTES_MAX } from '../src/lib/order.js'
import { BOWLS_PER_SLOT, collectionDays } from '../src/lib/slots.js'
import { getSetting, transaction } from './db.js'
import { Refusal } from './errors.js'
import { readMenu } from './menu.js'

/** How long a collection time is kept for someone who is paying. */
export const HOLD_MS = 12 * 60_000
/** Names, phone numbers and notes are wiped this long after collection. */
export const KEEP_DETAILS_DAYS = 30

const IN_PROGRESS = 'Your order is already going through. Give it a moment.'
const HOLDS_A_PLACE = "('pending', 'paid', 'preparing', 'ready', 'collected')"

/** All order rules live here. `now` is passed in so tests can choose the time. */
export function createOrders({ db, payments, now = () => new Date(), log = console }) {
  const byId = (id) => read(db.prepare('SELECT * FROM orders WHERE id = ?').get(id))
  const byRequest = (requestId) => read(db.prepare('SELECT * FROM orders WHERE request_id = ?').get(requestId))
  const byToken = (token) => read(db.prepare('SELECT * FROM orders WHERE token = ?').get(String(token)))
  const read = (row) => (row ? { ...row, lines: JSON.parse(row.lines) } : null)

  function days() {
    const rows = db
      .prepare(`SELECT collect_date || ' ' || collect_time AS slot, SUM(load) AS bowls FROM orders WHERE collect_date >= ? AND status IN ${HOLDS_A_PLACE} GROUP BY slot`)
      .all(londonParts(now()).date)
    return collectionDays(now(), Object.fromEntries(rows.map((r) => [r.slot, r.bowls])))
  }

  /** Checks an order and holds its collection time, all in one transaction so two people cannot take the last place. */
  function reserve(body) {
    return transaction(db, () => {
      if (byRequest(body.requestId)) throw new Refusal(409, IN_PROGRESS)
      if (getSetting(db, 'paused') === '1') throw new Refusal(409, 'Online orders are paused at the moment. Please order at the counter.')
      const items = Array.isArray(body.items) ? body.items.slice(0, 40) : []
      if (!items.length) throw new Refusal(422, 'Your order is empty.')
      if (!items.every(isLine)) throw new Refusal(422, `Choose between 1 and ${MAX_QTY} of each thing.`)
      const priced = priceBasket(readMenu(db), items)
      if (priced.problem) throw new Refusal(409, priced.problem)
      const load = orderLoad(priced)
      if (load > BOWLS_PER_SLOT) throw new Refusal(422, `Online orders go up to ${BOWLS_PER_SLOT} bowls. For more, call the café and they’ll plan it with you.`)
      const fields = checkoutProblems(body, days(), load)
      if (Object.keys(fields).length) throw new Refusal(422, 'Please check your details.', fields)
      const id = randomUUID()
      const at = now().getTime()
      db.prepare(
        `INSERT INTO orders (id, token, request_id, status, collect_date, collect_time, load, name, phone, notes, lines, total, created_at, held_until)
         VALUES (?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
      ).run(
        id, randomBytes(16).toString('base64url'), body.requestId, body.date, body.time, load,
        body.name.trim().slice(0, NAME_MAX), String(body.phone).trim(), String(body.notes ?? '').trim().slice(0, NOTES_MAX),
        JSON.stringify(priced.lines.map(({ name, bowl, salads, toppings, qty, each, total, allergens }) => ({ name, bowl, salads, toppings, qty, each, total, allergens }))),
        priced.total, at, at + HOLD_MS,
      )
      return byId(id)
    })
  }

  /** Moves an order on, or returns false when it is not in a state that allows it. */
  function move(id, to, extra = {}) {
    return transaction(db, () => {
      const order = byId(id)
      if (!order || !canMove(order.status, to)) return false
      const set = { status: to, ...extra }
      if (to === 'paid') {
        set.paid_at = now().getTime()
        set.number = db.prepare('SELECT COALESCE(MAX(number), 0) + 1 AS n FROM orders WHERE collect_date = ?').get(order.collect_date).n
      }
      const keys = Object.keys(set)
      db.prepare(`UPDATE orders SET ${keys.map((k) => `${k} = ?`).join(', ')} WHERE id = ?`).run(...Object.values(set), id)
      return true
    })
  }

  const markPaid = (id, intent = null) => move(id, 'paid', { payment_intent: intent })

  /** Starts an order and returns { token, url }. Sending the same requestId again returns the same order. */
  async function place(body) {
    if (typeof body.requestId !== 'string' || !/^[\w-]{16,64}$/.test(body.requestId)) throw new Refusal(400, 'Reload the page and try again.')
    const again = byRequest(body.requestId)
    if (again?.status === 'expired') throw new Refusal(409, 'That took too long, so your collection time was released. Please try again.')
    if (again && !again.payment_url) throw new Refusal(409, IN_PROGRESS)
    if (again) return { token: again.token, url: again.status === 'pending' ? again.payment_url : `/order/${again.token}` }
    await releaseLapsed()
    const order = reserve(body)
    try {
      const { ref, url } = await payments.start(order)
      db.prepare('UPDATE orders SET payment_ref = ?, payment_url = ? WHERE id = ?').run(ref, url, order.id)
      return { token: order.token, url }
    } catch (error) {
      log.error('payment could not start', order.id, error.message)
      move(order.id, 'expired')
      throw new Refusal(502, 'We could not reach the payment service. Nothing was charged. Please try again.')
    }
  }

  /** Gives up a held time, unless it turns out to have been paid for. */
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
    const { paid, intent } = await payments.check(order)
    if (paid) markPaid(order.id, intent)
    return byId(order.id)
  }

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

  const forDate = (date) =>
    db.prepare("SELECT * FROM orders WHERE collect_date = ? AND status NOT IN ('pending', 'expired') ORDER BY collect_time, number").all(date).map(read)

  /** Paid orders per upcoming day, for the staff screen's day tabs. */
  const waiting = () =>
    db.prepare(`SELECT collect_date AS date, COUNT(*) AS count FROM orders WHERE collect_date >= ? AND status IN (${ACTIVE.map(() => '?').join(', ')}) GROUP BY collect_date ORDER BY collect_date`).all(londonParts(now()).date, ...ACTIVE)

  function forgetOldDetails() {
    const { date } = londonParts(now())
    db.prepare("UPDATE orders SET name = '', phone = '', notes = '' WHERE collect_date < ? AND phone <> ''").run(addDays(date, -KEEP_DETAILS_DAYS))
    db.prepare("DELETE FROM orders WHERE status = 'expired' AND created_at < ?").run(now().getTime() - 2 * 86_400_000)
  }

  return { byId, byToken, days, place, release, releaseLapsed, reconcile, markPaid, move, cancel, forDate, waiting, forgetOldDetails }
}

/** What a customer may see of an order: everything except internal ids and payment references. */
export const publicOrder = (o) => ({
  token: o.token, number: o.number, status: o.status, date: o.collect_date, time: o.collect_time,
  name: o.name, notes: o.notes, lines: o.lines, total: o.total, refunded: o.refunded === 1,
})

export const staffOrder = (o) => ({ ...publicOrder(o), id: o.id, phone: o.phone, paidAt: o.paid_at })
