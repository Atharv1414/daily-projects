import { createServer } from 'node:http'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { getRequestListener } from '@hono/node-server'
import { londonParts } from '../src/lib/hours.js'
import { launchChecks } from '../src/lib/launch.js'
import { createApp } from './app.js'
import { backUp } from './backup.js'
import { openDatabase } from './db.js'
import { publicDetails, readDetails } from './details.js'
import { readMenu, resetSoldOut } from './menu.js'
import { clearTestOrders, createOrders } from './orders.js'
import { createOutbox, smtp } from './outbox.js'
import { demoPayments, stripeClient, stripePayments } from './payments.js'
import { createRenderer } from './render.js'
import { createStaff } from './staff.js'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const MINUTE = 60_000

/** Everything still to do before going live, or an empty list. */
export function outstanding(db, config) {
  const env = { livePayments: config.livePayments, mail: Boolean(config.smtpUrl) }
  return launchChecks({ details: readDetails(db), menu: readMenu(db), env }).filter((c) => !c.done)
}

/**
 * Opens the database, checks the site is allowed to run, and starts serving. Tests change `now`,
 * and `config.stripeOptions` to use a stand-in for Stripe's servers.
 */
export async function start(config, now = () => new Date()) {
  process.chdir(root)
  const db = openDatabase(config.database)
  const log = console

  if (config.live) {
    const left = outstanding(db, config)
    if (left.length) throw new Error(`Cannot go live yet:\n${left.map((c) => `- ${c.label}: ${c.detail}`).join('\n')}`)
    const cleared = clearTestOrders(db)
    if (cleared) log.log(`Removed ${cleared} demo and test orders.`)
  }

  const payments = config.stripeKey
    ? stripePayments(stripeClient(config.stripeKey, config.stripeOptions), { webhookSecret: config.stripeWebhookSecret, publicUrl: config.publicUrl, live: config.livePayments })
    : demoPayments
  const outbox = createOutbox({
    db, now, log, live: config.live, from: config.mailFrom, alertEmail: config.alertEmail, publicUrl: config.publicUrl,
    transport: config.smtpUrl ? smtp(config.smtpUrl) : null,
    details: () => publicDetails(db, config.live),
  })
  const orders = createOrders({ db, payments, outbox, now, log })
  const staff = createStaff({ db, password: config.staffPassword, now: () => now().getTime() })

  // Hosts keep connections open for reuse. Closing them first, as Node would after 5 seconds, shows customers the odd "502 Bad Gateway".
  const server = createServer({ keepAliveTimeout: 2 * MINUTE, headersTimeout: 2 * MINUTE + 5000 })
  const vite = config.production
    ? null
    : await (await import('vite')).createServer({ root, appType: 'custom', server: { middlewareMode: true, hmr: { server } } })
  const app = createApp({ config, db, orders, payments, outbox, staff, now, log, ...(await createRenderer({ root, publicUrl: config.publicUrl, vite })) })
  const listener = getRequestListener(app.fetch)
  server.on('request', (req, res) => (vite ? vite.middlewares(req, res, () => listener(req, res)) : listener(req, res)))

  let dailyDone = ''
  const chores = {
    'sold-out dishes were not put back': () => resetSoldOut(db, londonParts(now()).date),
    'held times were not released': () => orders.releaseLapsed(),
    'unseen orders were not checked': () => orders.warnUnseen(),
    'emails were not sent': () => outbox.flush(),
    'the daily backup or clean-up failed': () => {
      const { date } = londonParts(now())
      if (dailyDone === date) return
      orders.forgetOldDetails()
      backUp(db, config.database, date)
      dailyDone = date
    },
  }
  let sweeping = false
  /** Runs at start-up, to catch up on anything missed while the server was off, and then every minute. */
  async function sweep() {
    if (sweeping) return
    sweeping = true
    for (const [problem, chore] of Object.entries(chores)) {
      try {
        await chore()
      } catch (error) {
        outbox.alert(problem, error.stack)
      }
    }
    sweeping = false
  }
  const everyMinute = setInterval(sweep, MINUTE)

  server.listen(config.port, () => {
    log.log(`Saladoux (${config.siteStatus}, ${payments.mode} payments, emails ${outbox.on ? 'on' : 'off'}) at ${config.publicUrl}`)
    if (!config.production) log.log(`Staff screen at ${config.publicUrl}/staff (password in .env.example)`)
    sweep()
  })

  for (const signal of ['SIGTERM', 'SIGINT']) {
    process.on(signal, () => {
      clearInterval(everyMinute)
      // Let requests in progress finish, then hang up on browsers that are only keeping a line open.
      setInterval(() => server.closeIdleConnections(), 200).unref()
      server.close(async () => {
        await outbox.idle()
        db.close()
        process.exit(0)
      })
      setTimeout(() => process.exit(1), 8000).unref()
    })
  }
  return { server, sweep }
}
