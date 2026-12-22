// @ts-check
import nodemailer from 'nodemailer'
import { write } from './emails.js'
import { readOrder } from './orders.js'

const MINUTE = 60_000
/** Minutes to wait after each failed try. When they run out, the email is given up on. */
const WAITS = [1, 2, 5, 15, 30, 60, 120]

/** SMTP works with every mail provider, so the café can use whichever it has. Always encrypted, except to this computer. */
export const smtp = (url) => nodemailer.createTransport({
  url,
  requireTLS: !['localhost', '127.0.0.1'].includes(new URL(url).hostname),
  connectionTimeout: 10_000,
  greetingTimeout: 10_000,
  socketTimeout: 20_000,
})

/**
 * Emails wait in the database until the mail server accepts them, so none is lost when that
 * server is down or this one restarts. Each order gets each kind of email once.
 *
 * Until the site is live, every email goes to ALERT_EMAIL instead of the address typed in, so a
 * public demo cannot be used to send messages to strangers.
 */
export function createOutbox({ db, transport = null, from = '', live = false, alertEmail = '', publicUrl = '', details, now = () => new Date(), log = console }) {
  const addresses = (kind, order) => {
    if (!live) return [alertEmail]
    return ['confirmed', 'cancelled'].includes(kind) ? [order.email] : [...new Set([details().email, alertEmail])]
  }

  async function send(kind, order, addresses, label = '') {
    const to = addresses.filter(Boolean).map((address) => ({ name: '', address }))
    if (!to.length) return
    const cafe = details()
    const { subject, text, html } = write(kind, order, { details: cafe, url: publicUrl })
    await transport.sendMail({
      from,
      to,
      ...(cafe.email ? { replyTo: { name: '', address: cafe.email } } : {}),
      subject: `${label}${subject}`,
      text,
      html,
      headers: { 'Auto-Submitted': 'auto-generated' },
    })
  }

  async function sendAll() {
    for (;;) {
      const row = db.prepare('SELECT * FROM emails WHERE next_try_at <= ? ORDER BY next_try_at, id LIMIT 1').get(now().getTime())
      if (!row) return
      const finish = (sentAt, nextTry) => db.prepare('UPDATE emails SET sent_at = ?, tries = tries + 1, next_try_at = ? WHERE id = ?').run(sentAt, nextTry, row.id)
      try {
        const order = readOrder(db, row.order_id)
        await send(row.kind, order, addresses(row.kind, order), live ? '' : '[Demo] ')
        finish(now().getTime(), null)
      } catch (error) {
        // A refused address will be refused again. Anything else, such as a server being down, is worth another go.
        const refused = error.code === 'EENVELOPE' && !(error.responseCode < 500)
        const wait = refused ? undefined : WAITS[row.tries]
        log.error(`email "${row.kind}" for order ${row.order_id} was not sent (${error.message}). ${wait ? `Trying again in ${wait} min.` : 'Giving up.'}`)
        finish(null, wait ? now().getTime() + wait * MINUTE : null)
      }
    }
  }

  let sending = null
  const lastAlert = new Map()
  return {
    on: Boolean(transport),
    /** Adds an email to send. Safe inside a transaction, so it is only kept if the change it is about is. */
    queue(orderId, kind) {
      if (transport) db.prepare('INSERT OR IGNORE INTO emails (order_id, kind, next_try_at) VALUES (?, ?, ?)').run(orderId, kind, now().getTime())
    },
    /** Sends whatever is due, one at a time. */
    flush() {
      if (!transport) return Promise.resolve()
      sending ??= sendAll().catch((error) => log.error('emails could not be sent', error)).finally(() => { sending = null })
      return sending
    },
    /** Sends ALERT_EMAIL what a customer would get for this order, to see that it arrives. */
    sample: (order) => send('confirmed', order, [alertEmail], '[Sample] '),
    /** Resolves once nothing is part-way through being sent. */
    idle: () => sending ?? Promise.resolve(),
    /** Tells whoever looks after the site that something needs a person, at most once an hour about the same thing. */
    async alert(about, detail) {
      log.error(`ALERT ${about}: ${detail}`)
      const at = now().getTime()
      if (!transport || !alertEmail || lastAlert.get(about) > at - 60 * MINUTE) return
      lastAlert.set(about, at)
      await transport.sendMail({ from, to: { name: '', address: alertEmail }, subject: `Saladoux website: ${about}`, text: `${detail}\n\n${publicUrl}` }).catch((error) => log.error('alert was not sent', error.message))
    },
  }
}
