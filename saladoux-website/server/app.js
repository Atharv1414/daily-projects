import { getConnInfo } from '@hono/node-server/conninfo'
import { serveStatic } from '@hono/node-server/serve-static'
import { Hono } from 'hono'
import { bodyLimit } from 'hono/body-limit'
import { compress } from 'hono/compress'
import { deleteCookie, getCookie, setCookie } from 'hono/cookie'
import { secureHeaders } from 'hono/secure-headers'
import { CAFE } from '../src/lib/cafe.js'
import { launchChecks } from '../src/lib/launch.js'
import { londonParts } from '../src/lib/hours.js'
import { PAGES, resolve } from '../src/lib/pages.js'
import { getSetting, setSetting } from './db.js'
import { Refusal } from './errors.js'
import { createLimit } from './limit.js'
import { addSalad, readMenu, updateItem } from './menu.js'
import { publicOrder, staffOrder } from './orders.js'

const COOKIE = 'saladoux_staff'
const MINUTE = 60_000

export function createApp({ config, db, orders, payments, staff, renderPage, renderStaff, now = () => new Date(), log = console }) {
  const app = new Hono()
  const live = config.siteStatus === 'live'

  const shop = () => ({
    now: now().toISOString(),
    live,
    payments: payments.mode,
    paused: getSetting(db, 'paused') === '1',
    menu: readMenu(db),
    days: orders.days(),
    ...(live ? {} : { checks: launchChecks({ cafe: CAFE, menu: readMenu(db), env: { livePayments: config.livePayments } }) }),
  })

  const clientIp = (c) => {
    // The proxy in front of us adds the last address; anything before it was sent by the client.
    if (config.trustProxy) return c.req.header('x-forwarded-for')?.split(',').at(-1).trim() ?? 'unknown'
    try {
      return getConnInfo(c).remote.address ?? 'unknown'
    } catch {
      return 'unknown'
    }
  }
  const limited = (max, windowMs) => {
    const allow = createLimit(max, windowMs)
    return async (c, next) => {
      if (!allow(clientIp(c))) throw new Refusal(429, 'Too many tries. Wait a few minutes and try again.')
      await next()
    }
  }
  const json = async (c) => {
    const body = await c.req.json().catch(() => null)
    if (body === null || typeof body !== 'object' || Array.isArray(body)) throw new Refusal(400, 'That request could not be read.')
    return body
  }

  app.onError((error, c) => {
    if (error instanceof Refusal) return c.json({ error: error.message, fields: error.fields }, error.status)
    log.error(`${c.req.method} ${c.req.path}`, error)
    return c.json({ error: 'Something went wrong on our side. Please try again.' }, 500)
  })

  app.use(compress())
  if (config.production) {
    app.use(
      secureHeaders({
        contentSecurityPolicy: {
          defaultSrc: ["'self'"],
          styleSrcAttr: ["'unsafe-inline'"],
          imgSrc: ["'self'", 'data:'],
          objectSrc: ["'none'"],
          baseUri: ["'none'"],
          formAction: ["'self'"],
          frameAncestors: ["'none'"],
        },
        xFrameOptions: 'DENY',
        referrerPolicy: 'strict-origin-when-cross-origin',
        strictTransportSecurity: config.publicUrl.startsWith('https://') ? 'max-age=31536000' : false,
        permissionsPolicy: { camera: [], microphone: [], geolocation: [] },
      }),
    )
  }
  app.use(async (c, next) => {
    await next()
    if (!live) c.header('X-Robots-Tag', 'noindex, nofollow')
  })

  app.get('/healthz', (c) => {
    db.prepare('SELECT 1').get()
    return c.json({ ok: true })
  })

  // ---- payments webhook: signed by Stripe, needs the untouched body, so it comes before the JSON rules
  app.post('/api/stripe/webhook', bodyLimit({ maxSize: 512 * 1024 }), async (c) => {
    if (!payments.readWebhook) return c.json({ error: 'Stripe is not set up.' }, 404)
    let event
    try {
      event = payments.readWebhook(await c.req.text(), c.req.header('stripe-signature'))
    } catch {
      return c.json({ error: 'Bad signature.' }, 400)
    }
    if (event?.paid) orders.markPaid(event.orderId, event.intent)
    else if (event?.expired) orders.move(event.orderId, 'expired')
    return c.json({ received: true })
  })

  const api = new Hono()
  api.use(bodyLimit({ maxSize: 32 * 1024, onError: () => { throw new Refusal(413, 'That is too much to send at once.') } }))
  api.use(async (c, next) => {
    // Other sites cannot send JSON here without the browser asking first, and we never say yes.
    if (c.req.method !== 'GET' && !c.req.header('content-type')?.startsWith('application/json')) throw new Refusal(415, 'Send JSON.')
    c.header('Cache-Control', 'no-store')
    await next()
  })

  // ---- customers
  api.get('/shop', (c) => c.json(shop()))
  api.post('/orders', limited(20, 10 * MINUTE), async (c) => c.json(await orders.place(await json(c)), 201))

  const findOrder = (c) => {
    const order = orders.byToken(c.req.param('token'))
    if (!order) throw new Refusal(404, 'We can’t find that order.')
    return order
  }
  api.get('/orders/:token', async (c) => c.json(publicOrder(await orders.reconcile(findOrder(c)))))
  api.post('/orders/:token/release', async (c) => {
    const order = findOrder(c)
    await orders.release(order)
    return c.json(publicOrder(orders.byId(order.id)))
  })
  api.post('/orders/:token/demo-payment', async (c) => {
    if (payments.mode !== 'demo') throw new Refusal(404, 'Not found.')
    const order = findOrder(c)
    if (order.status === 'expired') throw new Refusal(409, 'Your collection time was released. Go back and choose another.')
    orders.markPaid(order.id)
    return c.json(publicOrder(orders.byId(order.id)))
  })

  // ---- staff
  const secure = config.publicUrl.startsWith('https://')
  api.post('/staff/session', limited(8, 15 * MINUTE), async (c) => {
    const token = staff.signIn((await json(c)).password)
    if (!token) throw new Refusal(401, 'That password is not right.')
    setCookie(c, COOKIE, token, { httpOnly: true, sameSite: 'Strict', secure, path: '/', maxAge: staff.maxAge })
    return c.json({ ok: true })
  })
  const team = new Hono()
  team.use(async (c, next) => {
    if (!staff.isSignedIn(getCookie(c, COOKIE))) throw new Refusal(401, 'Sign in to see this.')
    await next()
  })
  team.get('/board', (c) => {
    const today = londonParts(now()).date
    const date = /^\d{4}-\d\d-\d\d$/.test(c.req.query('date') ?? '') ? c.req.query('date') : today
    return c.json({ today, date, orders: orders.forDate(date).map(staffOrder), waiting: orders.waiting(), paused: getSetting(db, 'paused') === '1', payments: payments.mode })
  })
  team.post('/orders/:id/status', async (c) => {
    const { status } = await json(c)
    const id = c.req.param('id')
    if (status === 'cancelled') return c.json(staffOrder(await orders.cancel(id)))
    if (!['preparing', 'ready', 'collected'].includes(status) || !orders.move(id, status)) throw new Refusal(409, 'That order has already moved on. The list is up to date now.')
    return c.json(staffOrder(orders.byId(id)))
  })
  team.get('/menu', (c) => c.json(readMenu(db)))
  team.post('/menu', async (c) => c.json(addSalad(db, await json(c), { live }), 201))
  team.patch('/menu/:id', async (c) => c.json(updateItem(db, c.req.param('id'), await json(c), { live })))
  team.put('/paused', async (c) => {
    const paused = (await json(c)).paused === true
    setSetting(db, 'paused', paused ? '1' : '0')
    return c.json({ paused })
  })
  team.delete('/session', (c) => {
    staff.signOut(getCookie(c, COOKIE))
    deleteCookie(c, COOKIE, { path: '/', secure })
    return c.json({ ok: true })
  })
  api.route('/staff', team)
  api.all('*', () => { throw new Refusal(404, 'Not found.') })
  app.route('/api', api)

  // ---- files and pages
  if (config.production) {
    app.use('/assets/*', async (c, next) => {
      await next()
      if (c.res.ok) c.header('Cache-Control', 'public, max-age=31536000, immutable')
    })
    app.use(serveStatic({ root: 'dist/client', index: 'none' }))
  }

  app.get('/robots.txt', (c) => c.text(live ? `User-agent: *\nDisallow: /staff\nDisallow: /api\nSitemap: ${config.publicUrl}/sitemap.xml\n` : 'User-agent: *\nAllow: /\n'))
  app.get('/sitemap.xml', (c) => {
    const urls = PAGES.filter((p) => !p.private).map((p) => `<url><loc>${config.publicUrl}${p.path}</loc></url>`)
    return c.body(`<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${urls.join('')}</urlset>`, 200, { 'Content-Type': 'application/xml' })
  })

  app.get('/staff', async (c) => {
    c.header('Cache-Control', 'no-store')
    return c.html(await renderStaff())
  })

  app.get('*', async (c) => {
    const { page, params } = resolve(c.req.path)
    const state = shop()
    let status = page.id === 'missing' || (page.id === 'owner' && live) || (page.id === 'pay' && payments.mode !== 'demo') ? 404 : 200
    if (params.token) {
      const order = orders.byToken(params.token)
      if (order) state.order = publicOrder(await orders.reconcile(order).catch(() => order))
      else status = 404
    }
    c.header('Cache-Control', page.private ? 'no-store' : 'no-cache')
    const url = status === 404 ? '/not-found' : c.req.path
    return c.html(await renderPage({ url, search: new URL(c.req.url).search, state, page: resolve(url).page, live }), status)
  })

  return app
}
