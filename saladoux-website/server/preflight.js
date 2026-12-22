// @ts-check
import { randomUUID } from 'node:crypto'
import { existsSync, readdirSync, statSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import { setTimeout as pause } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { londonParts } from '../src/lib/hours.js'
import { readConfig } from './config.js'
import { getSetting } from './db.js'
import { publicDetails } from './details.js'
import { createOutbox, smtp } from './outbox.js'
import { stripeClient, stripePayments, WEBHOOK_EVENTS } from './payments.js'
import { outstanding } from './start.js'

/**
 * Tries out what the tests cannot: the real Stripe account, the real mail service, the disk and
 * the web address. Run it where the site runs.
 *   npm run preflight             everything, with a sample email and, on a test key, a test payment
 *   npm run preflight -- --quick  what can be checked before a new version starts, with no database
 * No real money ever moves. On a live key it only opens a payment page and closes it again.
 */
const ok = (says) => ({ state: 'ok', says })
const note = (says) => ({ state: 'note', says })
const problem = (says) => ({ state: 'problem', says })
/** The useful part of an error. A failed connection keeps it in `cause`, sometimes as only a code. */
const why = (error) => error.cause?.message || error.cause?.code || error.message

const sampleOrder = (email) => ({
  id: `preflight-${randomUUID()}`, token: 'sample', number: 1, name: 'Sample Customer', email: email || 'sample@example.com', phone: '', notes: '',
  collect_date: londonParts(new Date()).date, collect_time: '12:30', total: 800,
  lines: [{ name: 'Small bowl', salads: ['Sumac tomatoes', 'Squash and kale orzo'], toppings: [], qty: 1, each: 800, total: 800, allergens: null }],
})

async function* checkStripe(config, { db, quick, stripeOptions, patience }) {
  if (!config.stripeKey) return yield note('No Stripe key, so customers see the pretend payment page.')
  const stripe = stripeClient(config.stripeKey, stripeOptions)
  const payments = stripePayments(stripe, { webhookSecret: config.stripeWebhookSecret, publicUrl: config.publicUrl, live: config.livePayments })

  // A restricted key can do the site's job without being allowed to look at these two.
  const ifAllowed = (asking) => asking.catch((error) => { if (error.type !== 'StripePermissionError') throw error })

  const account = await ifAllowed(stripe.accounts.retrieveCurrent())
  if (config.livePayments && account?.charges_enabled === false) yield problem('The Stripe account can’t take payments yet. Sign in to Stripe to see what it still wants to know about the business.')

  const address = `${config.publicUrl}/api/stripe/webhook`
  const endpoints = await ifAllowed(stripe.webhookEndpoints.list({ limit: 100 }))
  const endpoint = endpoints?.data.find((e) => e.url === address)
  const missing = endpoint?.enabled_events.includes('*') ? [] : WEBHOOK_EVENTS.filter((e) => !endpoint?.enabled_events.includes(e))
  if (!endpoints) yield note(`This key isn’t allowed to look at webhooks. Check in Stripe that one goes to ${address} and sends ${WEBHOOK_EVENTS.join(', ')}.`)
  else if (!endpoint) yield problem(`Stripe has no webhook for ${address}. Add one that sends ${WEBHOOK_EVENTS.join(', ')}.`)
  else if (endpoint.status !== 'enabled') yield problem('The webhook is switched off in Stripe.')
  else if (missing.length) yield problem(`The webhook in Stripe also has to send ${missing.join(', ')}.`)
  else yield ok('The webhook is set up in Stripe.')

  const heard = db && getSetting(db, 'stripeHeard')
  const order = sampleOrder(config.alertEmail)
  const { ref } = await payments.start(order)
  if (!(await payments.close({ payment_ref: ref }))) yield problem('Stripe opened a payment page but would not close it.')
  else yield ok(`Stripe opened and closed a payment page (${payments.mode} key).`)

  if (db && (endpoint || !endpoints)) {
    // Closing the page makes Stripe send a message, which the site only accepts if its signing secret is right.
    const until = Date.now() + patience
    while (getSetting(db, 'stripeHeard') === heard && Date.now() < until) await pause(250)
    yield getSetting(db, 'stripeHeard') === heard
      ? problem('Stripe’s messages aren’t getting through to the site. Check that STRIPE_WEBHOOK_SECRET belongs to this webhook, then look at its failed deliveries in Stripe.')
      : ok('Stripe’s messages reach the site.')
  }

  if (config.livePayments || quick) return
  const payment = await stripe.paymentIntents.create({ amount: order.total, currency: 'gbp', payment_method: 'pm_card_visa', confirm: true, automatic_payment_methods: { enabled: true, allow_redirects: 'never' }, metadata: { order: order.id } })
  await payments.refund({ payment_intent: payment.id })
  const charge = await stripe.charges.retrieve(String(payment.latest_charge))
  yield charge.refunded && charge.metadata.order === order.id ? ok('A test payment was taken and refunded.') : problem('A test payment was taken, but Stripe does not show it as refunded.')
}

async function* checkEmail(config, { db, quick }) {
  if (!config.smtpUrl) return yield note('No mail server, so no emails are sent.')
  const transport = smtp(config.smtpUrl)
  await transport.verify()
  yield ok('The mail server accepts the sign-in.')
  if (quick || !db) return
  if (!config.alertEmail) return yield note('Set ALERT_EMAIL to be sent a sample order email.')
  const outbox = createOutbox({ db, transport, from: config.mailFrom, alertEmail: config.alertEmail, publicUrl: config.publicUrl, details: () => publicDetails(db, config.live) })
  await outbox.sample(sampleOrder(config.alertEmail))
  yield note(`A sample order email is on its way to ${config.alertEmail}. Check that it arrives, and not in junk.`)
}

async function* checkSite(config, { get }) {
  const answer = await get(`${config.publicUrl}/healthz`).catch((error) => ({ ok: false, status: why(error) }))
  if (!answer.ok) return yield problem(`${config.publicUrl} isn’t working (${answer.status}).`)
  yield ok(`${config.publicUrl} is up.`)
  const { knowsVisitors } = await answer.json()
  if (!knowsVisitors) yield problem('The site can’t tell visitors apart, so they all share one limit on orders. Set CLIENT_IP_HEADER to the header your host puts the visitor’s address in.')
  const leadsTo = async (from, to) => (await get(from, { redirect: 'manual' }).catch(() => null))?.headers.get('location')?.startsWith(to)
  for (const host of config.redirectFrom) {
    yield (await leadsTo(`https://${host}/`, config.publicUrl)) ? ok(`${host} leads to the site.`) : problem(`https://${host} doesn’t lead to ${config.publicUrl}. Check its DNS records and certificate.`)
  }
  const { protocol, port } = new URL(config.publicUrl)
  if (protocol !== 'https:' || port) return
  yield (await leadsTo(config.publicUrl.replace('https:', 'http:'), 'https:')) ? ok('http leads to https.') : problem('The http address doesn’t lead to the https one. Your host has a setting for this.')
}

async function* checkDatabase(config, { db }) {
  if (!db) return yield note(`There is no database at ${config.database} yet.`)
  const folder = dirname(resolve(config.database))
  if (config.production) {
    yield statSync(folder).dev === statSync('/').dev
      ? note(`${folder} is not a disk of its own. Many hosts wipe the main disk at every update, which would lose every order. Check that yours keeps it.`)
      : ok('The database is on a disk of its own.')
  }
  const backups = existsSync(join(folder, 'backups')) ? readdirSync(join(folder, 'backups')).filter((f) => /^\d{4}-\d\d-\d\d\.db$/.test(f)).sort() : []
  yield backups.length ? ok(`The last backup is from ${backups.at(-1).slice(0, 10)}.`) : note('There is no backup yet. The site makes one a day.')
  const left = outstanding(db, config)
  if (!left.length) yield ok('Everything on the launch list is done.')
  else yield (config.live ? problem : note)(`Left on the launch list: ${left.map((c) => c.label).join(', ')}.`)
}

/** Returns [{ about, state, says }]. A check that cannot be made counts as a problem, and the others still run. */
export async function preflight(config, { quick = false, stripeOptions = {}, get = fetch, patience = 30_000 } = {}) {
  const db = !quick && existsSync(config.database) ? new DatabaseSync(config.database, { readOnly: true }) : null
  const checks = { Stripe: checkStripe, Email: checkEmail, ...(quick ? {} : { Website: checkSite, Database: checkDatabase }) }
  const report = []
  for (const [about, check] of Object.entries(checks)) {
    try {
      for await (const result of check(config, { db, quick, stripeOptions, get, patience })) report.push({ about, ...result })
    } catch (error) {
      report.push({ about, ...problem(`This could not be checked: ${why(error)}`) })
    }
  }
  db?.close()
  return report
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  process.chdir(resolve(dirname(fileURLToPath(import.meta.url)), '..'))
  try {
    const config = readConfig()
    console.log(`Checking the ${config.siteStatus} site at ${config.publicUrl}`)
    const report = await preflight(config, { quick: process.argv.includes('--quick') })
    const marks = { ok: 'ok     ', note: 'note   ', problem: 'PROBLEM' }
    for (const { about, state, says } of report) console.log(`${marks[state]}  ${about}: ${says}`)
    const problems = report.filter((r) => r.state === 'problem').length
    console.log(problems ? `\n${problems} to fix.` : '\nNothing to fix.')
    process.exitCode = problems ? 1 : 0
  } catch (error) {
    console.error(/^Cannot start/.test(error.message) ? error.message : error)
    process.exitCode = 1
  }
}
