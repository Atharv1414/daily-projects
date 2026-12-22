import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { publicDetails, updateDetails } from '../server/details.js'
import { KINDS } from '../server/emails.js'
import { createOutbox, smtp } from '../server/outbox.js'
import { CONCEPT_WITH_MAIL, LIVE, quiet, REAL_DETAILS, testServer } from './helpers.js'
import { fakeMailServer } from './stand-ins.js'

function liveServer() {
  const s = testServer({ env: LIVE })
  updateDetails(s.db, REAL_DETAILS, { live: true, today: '2027-01-05' })
  return s
}
const failWith = (s, error) => s.transport.sendMail.mockRejectedValueOnce(Object.assign(new Error(error.code), error))
const waiting = (s) => s.db.prepare('SELECT tries, next_try_at, sent_at FROM emails').all().map((r) => ({ ...r }))

describe('the order email', () => {
  it('tells the customer everything the law wants in writing, in both versions', async () => {
    const s = liveServer()
    const { token } = await s.paidOrder({ notes: 'No sesame' })
    expect(s.inbox).toHaveLength(1)
    const [mail] = s.inbox
    expect(mail).toMatchObject({ to: [{ address: 'priya@example.com' }], from: 'orders@saladoux.test', replyTo: { address: 'hello@saladoux.test' }, subject: 'Your Saladoux order 1: Tuesday 5 January, 12pm' })
    const needed = [
      'Small bowl', 'Sumac tomatoes, Peas and green beans', 'Allergens not confirmed yet', 'No sesame', // what was ordered
      '£8', 'including any VAT', // what it cost
      'Tuesday 5 January at 12pm', '27 Paris Street, Exeter EX1 2JB', // when and where to collect it
      'Paris Street Salads Ltd', '01392 123456', 'hello@saladoux.test', 'company number 01234567', // who sold it
      '14-day right to cancel', 'match its description', 'refund you', // the right to cancel, and what to do if it is wrong
      `https://saladoux.test/order/${token}`, 'https://saladoux.test/policies',
    ]
    for (const words of needed) {
      expect(mail.text, words).toContain(words)
      expect(mail.html, words).toContain(words)
    }
  })

  it('cannot be used to put a page or a link of someone’s own in an email', async () => {
    const s = liveServer()
    await s.paidOrder({ name: '<img src=x onerror=alert(1)>', notes: '"><script>alert(1)</script>' })
    expect(s.inbox[0].html).not.toMatch(/<img|<script/)
    expect(s.inbox[0].html).toContain('&quot;&gt;&lt;script&gt;')
  })

  it('goes out once, however often we hear about the payment, and again if the order is cancelled', async () => {
    const s = liveServer()
    const { id } = await s.paidOrder()
    s.orders.markPaid(id)
    await s.outbox.flush()
    expect(s.inbox).toHaveLength(1)
    s.orders.move(id, 'cancelled', { refunded: 1 })
    await s.outbox.idle()
    expect(s.inbox[1].subject).toBe('Your Saladoux order 1 is cancelled')
    expect(s.inbox[1].text).toMatch(/refunded £8 to the card/)
  })

  it('never reaches the address someone types into the demo', async () => {
    const s = testServer({ env: CONCEPT_WITH_MAIL })
    await s.paidOrder()
    expect(s.inbox.map((m) => [m.to, m.subject])).toEqual([[[{ name: '', address: 'me@example.test' }], '[Demo] Your Saladoux order 1: Tuesday 5 January, 12pm']])
    const silent = testServer({ env: { ...CONCEPT_WITH_MAIL, ALERT_EMAIL: '' } })
    await silent.paidOrder()
    expect(silent.inbox).toEqual([])
  })
})

describe('sending', () => {
  it('tries again later when the mail server is down, even after a restart', async () => {
    const s = liveServer()
    failWith(s, { code: 'ESOCKET' })
    await s.paidOrder()
    expect(waiting(s)).toEqual([{ tries: 1, next_try_at: s.clock.at.getTime() + 60_000, sent_at: null }])
    s.clock.forward(2)
    const sent = []
    const restarted = createOutbox({ db: s.db, now: () => s.clock.at, log: quiet, live: true, from: 'a@b.test', publicUrl: '', transport: { sendMail: async (m) => sent.push(m) }, details: () => publicDetails(s.db, true) })
    await restarted.flush()
    expect(sent).toHaveLength(1)
    expect(waiting(s)[0]).toMatchObject({ tries: 2, next_try_at: null })
  })

  it('does not keep trying an address that does not exist', async () => {
    const s = liveServer()
    failWith(s, { code: 'EENVELOPE', responseCode: 550 })
    await s.paidOrder()
    expect(waiting(s)).toEqual([{ tries: 1, next_try_at: null, sent_at: null }])
    failWith(s, { code: 'EENVELOPE', responseCode: 450 }) // busy, not gone
    await s.paidOrder()
    expect(waiting(s)[1].next_try_at).not.toBeNull()
  })

  it('tells the kitchen when emails are not getting through, and gives up in the end', async () => {
    const s = liveServer()
    s.transport.sendMail.mockRejectedValue(new Error('down'))
    await s.paidOrder({ date: '2027-01-06' })
    const stuck = []
    for (let i = 0; i < 9; i += 1) {
      stuck.push(s.orders.alerts().emailsStuck)
      s.clock.forward(120)
      await s.outbox.flush()
    }
    expect(stuck.indexOf(true)).toBe(2)
    expect(waiting(s)).toEqual([{ tries: 8, next_try_at: null, sent_at: null }])
  })

  it('sends one alert an hour about the same thing', async () => {
    const s = liveServer()
    for (const about of ['fire', 'fire', 'flood']) await s.outbox.alert(about, 'details')
    s.clock.forward(61)
    await s.outbox.alert('fire', 'still')
    expect(s.inbox.map((m) => m.subject)).toEqual(['fire', 'flood', 'fire'].map((a) => `Saladoux website: ${a}`))
  })
})

describe('an order nobody has seen', () => {
  it('is emailed to the café when it is nearly due and no kitchen screen is open', async () => {
    const s = liveServer()
    await s.paidOrder({ time: '12:00', notes: 'No sesame' })
    s.clock.forward(30) // 11.32am, 28 minutes before
    s.orders.warnUnseen()
    await s.outbox.flush()
    expect(s.inbox).toHaveLength(1)
    s.clock.forward(10)
    s.orders.warnUnseen()
    s.orders.warnUnseen()
    await s.outbox.flush()
    expect(s.inbox).toHaveLength(2)
    expect(s.inbox[1]).toMatchObject({ to: [{ address: 'hello@saladoux.test' }, { address: 'me@example.test' }], subject: 'Order 1 is due at 12pm and the kitchen screen is off' })
    for (const words of ['Priya Shah', '07700 900456', 'No sesame', 'https://saladoux.test/staff']) expect(s.inbox[1].text).toContain(words)
  })

  it('is left to the kitchen while a screen is open', async () => {
    const s = liveServer()
    await s.signIn()
    await s.paidOrder({ time: '12:00' })
    s.clock.forward(45)
    await s.send('GET', '/api/staff/board') // open, but behind another tab
    s.orders.warnUnseen()
    expect(waiting(s)).toHaveLength(2)
    const t = liveServer()
    await t.signIn()
    await t.paidOrder({ time: '12:00' })
    t.clock.forward(45)
    await t.send('GET', '/api/staff/board?showing=1')
    t.orders.warnUnseen()
    expect(waiting(t)).toHaveLength(1)
  })
})

describe('over a real connection', () => {
  let server
  beforeAll(async () => { server = await fakeMailServer() })
  afterAll(() => server.close())

  it('every kind of email arrives whole, with its accents and pound signs', async () => {
    const s = liveServer()
    const { id } = await s.paidOrder({ name: 'Zoë O’Neill', notes: 'Crème fraîche, please. £5 note\n.\nThanks' })
    const outbox = createOutbox({ db: s.db, now: () => s.clock.at, log: quiet, live: true, from: 'Saladoux <orders@saladoux.test>', alertEmail: 'me@example.test', publicUrl: 'https://saladoux.test', transport: smtp(server.url), details: () => publicDetails(s.db, true) })
    s.db.exec('DELETE FROM emails')
    for (const kind of KINDS) outbox.queue(id, kind)
    await outbox.flush()
    expect(server.inbox).toHaveLength(KINDS.length)
    expect(server.inbox[0]).toMatchObject({ to: ['priya@example.com'], subject: 'Your Saladoux order 1: Tuesday 5 January, 12pm' })
    expect(server.inbox[0].headers).toMatch(/^From: Saladoux <orders@saladoux.test>$/m)
    expect(server.inbox[0].text).toContain('Your note: Crème fraîche, please. £5 note')
    expect(server.inbox[0].html).toMatch(/^<!doctype html>/)
  })

  it('refuses to send in the clear to a mail server on the internet', () => {
    expect(smtp('smtp://mail.example.com:587').options.requireTLS).toBe(true)
    expect(smtp('smtps://mail.example.com:465').options.secure).toBe(true)
    expect(smtp(server.url).options.requireTLS).toBe(false)
  })
})
