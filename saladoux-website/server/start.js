import { createServer } from 'node:http'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { getRequestListener } from '@hono/node-server'
import { CAFE } from '../src/lib/cafe.js'
import { launchChecks } from '../src/lib/launch.js'
import { createApp } from './app.js'
import { openDatabase } from './db.js'
import { readMenu } from './menu.js'
import { createOrders } from './orders.js'
import { demoPayments, stripePayments } from './payments.js'
import { createRenderer } from './render.js'
import { createStaff } from './staff.js'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')

/** Opens the database, checks the site is allowed to run, and starts serving. `now` is only changed by tests. */
export async function start(config, now = () => new Date()) {
  process.chdir(root)
  const db = openDatabase(config.database)

  if (config.siteStatus === 'live') {
    const open = launchChecks({ cafe: CAFE, menu: readMenu(db), env: config }).filter((c) => !c.done)
    if (open.length) throw new Error(`Cannot go live yet:\n${open.map((c) => `- ${c.label}: ${c.detail}`).join('\n')}`)
  }

  const payments = config.stripeKey
    ? stripePayments({ key: config.stripeKey, webhookSecret: config.stripeWebhookSecret, publicUrl: config.publicUrl, live: config.livePayments })
    : demoPayments
  const orders = createOrders({ db, payments, now })
  const staff = createStaff({ db, password: config.staffPassword })

  const server = createServer()
  const vite = config.production
    ? null
    : await (await import('vite')).createServer({ root, appType: 'custom', server: { middlewareMode: true, hmr: { server } } })
  const app = createApp({ config, db, orders, payments, staff, now, ...(await createRenderer({ root, publicUrl: config.publicUrl, vite })) })
  const listener = getRequestListener(app.fetch)
  server.on('request', (req, res) => (vite ? vite.middlewares(req, res, () => listener(req, res)) : listener(req, res)))

  const everyMinute = setInterval(() => orders.releaseLapsed().catch((e) => console.error('sweep failed', e)), 60_000)
  const everyDay = setInterval(() => orders.forgetOldDetails(), 24 * 60 * 60_000)
  orders.forgetOldDetails()

  server.listen(config.port, () => {
    console.log(`Saladoux (${config.siteStatus}, ${payments.mode} payments) at ${config.publicUrl}`)
    if (!config.production) console.log(`Staff screen at ${config.publicUrl}/staff (password in .env.example)`)
  })

  for (const signal of ['SIGTERM', 'SIGINT']) {
    process.on(signal, () => {
      clearInterval(everyMinute)
      clearInterval(everyDay)
      server.close(() => {
        db.close()
        process.exit(0)
      })
      server.closeIdleConnections()
      setTimeout(() => process.exit(1), 8000).unref()
    })
  }
}
