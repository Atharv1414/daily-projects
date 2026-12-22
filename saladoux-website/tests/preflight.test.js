import { mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { getRequestListener } from '@hono/node-server'
import { afterEach, expect, it } from 'vitest'
import { backUp } from '../server/backup.js'
import { readConfig } from '../server/config.js'
import { openDatabase } from '../server/db.js'
import { stripeClient, stripePayments } from '../server/payments.js'
import { preflight } from '../server/preflight.js'
import { testServer } from './helpers.js'
import { fakeMailServer, fakeStripe } from './stand-ins.js'

const tidyUp = []
afterEach(async () => { for (const undo of tidyUp.splice(0).reverse()) await undo() })

/** A demo site running on this computer with a test key and a mail server, and what preflight says about it. */
async function check({ env = {}, siteSecret = 'whsec_right', stripe: options = {}, quick = false, backup = true } = {}) {
  const folder = mkdtempSync(join(tmpdir(), 'saladoux-preflight-'))
  const database = join(folder, 'saladoux.db')
  const db = openDatabase(database)
  const mail = await fakeMailServer()
  let handle
  const server = createServer((req, res) => handle(req, res))
  await new Promise((done) => { server.listen(0, done) })
  const url = `http://localhost:${server.address().port}`
  const stripe = await fakeStripe({ secret: 'whsec_right', webhook: () => `${url}/api/stripe/webhook`, ...options })
  tidyUp.push(() => rmSync(folder, { recursive: true }), () => db.close(), () => { server.close(); server.closeAllConnections() }, mail.close, stripe.close)

  const settings = { PUBLIC_URL: url, DATABASE: database, STRIPE_SECRET_KEY: 'sk_test_good', STRIPE_WEBHOOK_SECRET: siteSecret, SMTP_URL: mail.url, MAIL_FROM: 'orders@saladoux.test', ALERT_EMAIL: 'me@example.test', ...env }
  const config = readConfig(settings)
  const payments = config.stripeKey ? stripePayments(stripeClient(config.stripeKey, stripe.options), { webhookSecret: siteSecret, publicUrl: url, live: false }) : undefined
  handle = getRequestListener(testServer({ db, env: settings, payments }).app.fetch)
  if (backup) backUp(db, database, '2027-01-05')

  const report = await preflight(config, { quick, stripeOptions: stripe.options, patience: 700 })
  return { mail, stripe, says: report.map((r) => `${r.state} ${r.about}: ${r.says}`), problems: report.filter((r) => r.state === 'problem').map((r) => r.says) }
}

it('finds nothing to fix on a site that is set up properly', async () => {
  const { says, problems, mail, stripe } = await check()
  expect(problems).toEqual([])
  expect(says).toEqual([
    'ok Stripe: The webhook is set up in Stripe.',
    'ok Stripe: Stripe opened and closed a payment page (test key).',
    'ok Stripe: Stripe’s messages reach the site.',
    'ok Stripe: A test payment was taken and refunded.',
    'ok Email: The mail server accepts the sign-in.',
    'note Email: A sample order email is on its way to me@example.test. Check that it arrives, and not in junk.',
    expect.stringMatching(/^ok Website: http:\/\/localhost:\d+ is up\.$/),
    'ok Database: The last backup is from 2027-01-05.',
    'note Database: Left on the launch list: Allergens for every dish, Real prices, Phone, email and business name, How much the kitchen can take, Holiday closing dates, Ordering terms and privacy notice, Stripe account.',
  ])
  expect(mail.inbox).toEqual([expect.objectContaining({ to: ['me@example.test'], subject: expect.stringContaining('[Sample] Your Saladoux order 1') })])
  expect([...stripe.sessions.values()].map((s) => s.status ?? s.refunded)).toEqual(['expired', true]) // nothing is left open or unrefunded
})

it('finds a webhook that is missing, incomplete or signed with another secret', async () => {
  expect((await check({ stripe: { endpoint: () => 'https://old-address.test/api/stripe/webhook' } })).problems).toEqual([expect.stringMatching(/^Stripe has no webhook for http:\/\/localhost:\d+\/api\/stripe\/webhook\. Add one that sends checkout\.session\.completed/)])
  expect((await check({ stripe: { events: ['checkout.session.completed', 'checkout.session.expired'] } })).problems).toEqual(['The webhook in Stripe also has to send charge.refunded, refund.failed.'])
  expect((await check({ stripe: { events: ['*'] } })).problems).toEqual([])
  expect((await check({ siteSecret: 'whsec_wrong' })).problems).toEqual([expect.stringMatching(/^Stripe’s messages aren’t getting through/)])
})

it('works with a restricted key that may not look at webhooks', async () => {
  const { problems, says } = await check({ env: { STRIPE_SECRET_KEY: 'rk_test_good' } })
  expect(problems).toEqual([])
  expect(says).toContainEqual(expect.stringMatching(/^note Stripe: This key isn’t allowed to look at webhooks\. Check in Stripe that one goes to/))
  expect(says).toContain('ok Stripe: Stripe’s messages reach the site.')
})

it('finds another address that does not lead to the site', async () => {
  expect((await check({ env: { REDIRECT_FROM: 'www.saladoux.invalid' } })).problems).toEqual([expect.stringMatching(/^https:\/\/www\.saladoux\.invalid doesn’t lead to http:\/\/localhost/)])
})

it('finds a refused key, and still checks everything else', async () => {
  const { problems, says } = await check({ env: { STRIPE_SECRET_KEY: 'sk_test_bad' } })
  expect(problems).toEqual(['This could not be checked: Invalid API Key provided'])
  expect(says).toContain('ok Email: The mail server accepts the sign-in.')
})

it('says so when the site itself cannot be reached', async () => {
  const report = await preflight(readConfig({ PUBLIC_URL: 'http://localhost:1', DATABASE: 'none.db' }))
  expect(report.filter((r) => r.state === 'problem').map((r) => r.says)).toEqual([expect.stringMatching(/^http:\/\/localhost:1 isn’t working \(.+\)\.$/)])
})

it('finds a mail server that cannot be reached and a host that hides who is calling', async () => {
  const { problems } = await check({ env: { SMTP_URL: 'smtp://127.0.0.1:1', CLIENT_IP_HEADER: 'X-Real-IP' } })
  expect(problems).toEqual([expect.stringMatching(/^This could not be checked: .*ECONNREFUSED/), expect.stringMatching(/^The site can’t tell visitors apart/)])
})

it('sends nothing and needs no database before a new version starts', async () => {
  const { problems, says, mail } = await check({ quick: true })
  expect(problems).toEqual([])
  expect(says).toHaveLength(3)
  expect(mail.inbox).toEqual([])
})

it('has only notes for a demo with nothing set up', async () => {
  const { problems, says } = await check({ backup: false, env: { STRIPE_SECRET_KEY: '', STRIPE_WEBHOOK_SECRET: '', SMTP_URL: '', MAIL_FROM: '' } })
  expect(problems).toEqual([])
  expect(says).toEqual(expect.arrayContaining(['note Stripe: No Stripe key, so customers see the pretend payment page.', 'note Email: No mail server, so no emails are sent.', 'note Database: There is no backup yet. The site makes one a day.']))
})
