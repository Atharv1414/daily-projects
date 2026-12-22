import { getConnInfo } from '@hono/node-server/conninfo'
import { serveStatic } from '@hono/node-server/serve-static'
import { Hono } from 'hono'
import { bodyLimit } from 'hono/body-limit'
import { compress } from 'hono/compress'
import { deleteCookie, getCookie, setCookie } from 'hono/cookie'
import { secureHeaders } from 'hono/secure-headers'
import { launchChecks } from '../src/lib/launch.js'
import { londonParts } from '../src/lib/hours.js'
import { PAGES, resolve } from '../src/lib/pages.js'
import { setSetting } from './db.js'
import { publicDetails, readDetails, updateDetails } from './details.js'
import { write } from './emails.js'
import { Refusal } from './errors.js'
import { createLimit } from './limit.js'
import { addSalad, readMenu, updateItem } from './menu.js'
import { publicOrder, staffOrder } from './orders.js'

const COOKIE = 'saladoux_staff'
const MINUTE = 60_000

/** Order links are private, so they are cut short in anything that is logged. */
const tidy = (path) => path.replace(/(\/(?:orders?|pay)\/[\w-]{4})[\w-]+/, '$1…')

const errorPage = (phone) => `<!doctype html><html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Something went wrong · Saladoux</title></head>
<body style="max-width:32rem;margin:15vh auto;padding:0 1.5rem;font:1.1rem/1.5 system-ui,sans-serif;color:#1b2616"><h1>Something went wrong</h1><p>That’s our fault, not yours. <a href="" style="color:#7a1240">Try again</a> in a moment, or call us on ${phone}.</p></body></html>`

export function createApp({ config, db, orders, payments, outbox, staff, renderPage, renderStaff, now = () => new Date(), log = console }) {
  const app = new Hono()
  const { live, secure } = config
  const today = () => londonParts(now()).date
  const checks = () => launchChecks({ details: readDetails(db), menu: readMenu(db), env: { livePayments: config.livePayments, mail: outbox.on } })

  const shop = () => ({
    now: now().toISOString(),
    live,
    payments: payments.mode,
    paused: orders.paused(),
    menu: readMenu(db),
    days: orders.days(),
    cafe: publicDetails(db, live),
    ...(live ? {} : { checks: checks() }),
  })

  /** Whether a request says who it is really from, rather than only which of the host's proxies passed it on. */
  const knowsVisitor = (c) => (config.clientIpHeader ? Boolean(c.req.header(config.clientIpHeader)) : !c.req.header('x-forwarded-for'))
  let warned = false
  const clientIp = (c) => {
    if (config.production && !warned && !knowsVisitor(c)) {
      warned = true
      outbox.alert('all visitors look the same', 'The site cannot tell visitors apart, so they all share one limit on orders. Set CLIENT_IP_HEADER to the header your host puts the visitor’s address in.')
    }
    // Set by the host's proxy, which knows who is really calling. If it lists several addresses, only the last was added by the proxy.
    if (config.clientIpHeader) return c.req.header(config.clientIpHeader)?.split(',').at(-1).trim() || 'unknown'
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
    outbox.alert('something broke', `${c.req.method} ${tidy(c.req.path)}\n${error.stack}`)
    if (!c.req.path.startsWith('/api/')) return c.html(errorPage(publicDetails(db, live).phone), 500)
    return c.json({ error: 'Something went wrong on our side. Please try again.' }, 500)
  })

  app.use(async (c, next) => {
    const began = performance.now()
    await next()
    const took = Math.round(performance.now() - began)
    if (c.res.status >= 500 || took > 3000 || !['GET', 'HEAD'].includes(c.req.method)) log.log(`${c.req.method} ${tidy(c.req.path)} ${c.res.status} ${took}ms`)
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
        strictTransportSecurity: secure ? 'max-age=31536000' : false,
        permissionsPolicy: { camera: [], microphone: [], geolocation: [] },
      }),
    )
  }
  app.use(async (c, next) => {
    await next()
    if (!live) c.header('X-Robots-Tag', 'noindex, nofollow')
  })

  // Someone's basket stays with the address they filled it at, and paying brings them back to PUBLIC_URL, so everyone has to start there.
  app.use(async (c, next) => {
    if (!config.redirectFrom.includes(c.req.header('host')?.toLowerCase()) || !['GET', 'HEAD'].includes(c.req.method) || /^\/(api\/|healthz)/.test(c.req.path)) return next()
    const { pathname, search } = new URL(c.req.url)
    c.header('Cache-Control', 'max-age=3600') // or browsers would remember it for good, even if the main address changes
    return c.redirect(config.publicUrl + pathname + search, 301)
  })

  app.get('/healthz', (c) => {
    db.prepare('SELECT 1').get()
    return c.json({ ok: true, knowsVisitors: knowsVisitor(c) })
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
    setSetting(db, 'stripeHeard', String(Date.now())) // preflight.js watches this to see that Stripe gets through
    // The café may take other payments through the same Stripe account. Those have no order here and are ignored.
    if (event?.type === 'completed' && event.paid && event.orderId) orders.markPaid(event.orderId, event.intent)
    if (event?.type === 'expired' && event.orderId) orders.move(event.orderId, 'expired')
    if (event?.type === 'refunded') orders.refundedInStripe(event)
    if (event?.type === 'refund failed') orders.refundFailed(event.intent)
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
  api.get('/orders/:token', async (c) => c.json(publicOrder(await orders.refresh(findOrder(c)))))
  api.post('/orders/:token/release', async (c) => {
    const order = findOrder(c)
    try {
      await orders.release(order)
    } catch (error) {
      log.error('hold could not be released', order.id, error.message)
      throw new Refusal(502, 'We can’t reach the payment service to check your earlier order. Please try again in a minute.')
    }
    return c.json(publicOrder(orders.byId(order.id)))
  })
  /** On the demo, shows the email a customer would get, because none is sent. */
  api.get('/orders/:token/email', (c) => {
    const order = findOrder(c)
    if (live || !order.number) throw new Refusal(404, 'Not found.')
    return c.html(write(order.status === 'cancelled' ? 'cancelled' : 'confirmed', order, { details: publicDetails(db, live), url: config.publicUrl }).html)
  })
  api.post('/orders/:token/demo-payment', async (c) => {
    if (payments.mode !== 'demo') throw new Refusal(404, 'Not found.')
    const order = findOrder(c)
    if (order.status === 'expired') throw new Refusal(409, 'Your collection time was released. Go back and choose another.')
    orders.markPaid(order.id)
    return c.json(publicOrder(orders.byId(order.id)))
  })

  /** A page that breaks in someone's browser says so here. What it sends is only logged, because anyone can send it. */
  api.post('/problem', limited(5, 10 * MINUTE), async (c) => {
    const { where, what } = await json(c)
    log.error('broken page', JSON.stringify([tidy(String(where)).slice(0, 200), c.req.header('user-agent')?.slice(0, 200), String(what).slice(0, 1500)]))
    outbox.alert('a page broke in someone’s browser', 'The details are in the server’s log, on the line that starts “broken page”.')
    return c.json({ ok: true })
  })

  // ---- staff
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
    if (c.req.query('showing') === '1') orders.screenSeen()
    const date = /^\d{4}-\d\d-\d\d$/.test(c.req.query('date') ?? '') ? c.req.query('date') : today()
    return c.json({
      today: today(), date, minutes: londonParts(now()).minutes, notice: readDetails(db).noticeMinutes, paused: orders.paused(),
      orders: orders.forDate(date).map(staffOrder), waiting: orders.waiting(), alerts: orders.alerts(),
    })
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
  team.patch('/menu/:id', async (c) => c.json(updateItem(db, c.req.param('id'), await json(c), { live, today: today() })))
  team.put('/paused', async (c) => {
    orders.pause((await json(c)).paused === true)
    return c.json({ paused: orders.paused() })
  })
  const cafe = () => ({ live, today: today(), details: readDetails(db), checks: checks(), waiting: orders.waiting() })
  team.get('/cafe', (c) => c.json(cafe()))
  team.patch('/cafe', async (c) => {
    updateDetails(db, await json(c), { live, today: today() })
    return c.json(cafe())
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
      if (order) state.order = publicOrder(await orders.refresh(order))
      else status = 404
    }
    c.header('Cache-Control', page.private ? 'no-store' : 'no-cache')
    const url = status === 404 ? '/not-found' : c.req.path
    return c.html(await renderPage({ url, search: new URL(c.req.url).search, state, page: resolve(url).page, live }), status)
  })

  return app
}
