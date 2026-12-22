import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import http from 'node:http'
import https from 'node:https'
import net from 'node:net'
import { join } from 'node:path'
import { stripeClient, WEBHOOK_EVENTS } from '../server/payments.js'

/**
 * Stand-ins for the companies a live site relies on: its host, its mail service and Stripe. With
 * them a launch can be rehearsed on one computer, using the site's real mail and Stripe code.
 */
const listen = (server, port = 0) => new Promise((done) => { server.listen(port, '127.0.0.1', () => done(server.address().port)) })

const decode = (body, encoding) => {
  if (/base64/i.test(encoding)) return Buffer.from(body, 'base64').toString()
  if (!/quoted-printable/i.test(encoding)) return body
  return Buffer.from(body.replace(/=\r\n/g, '').replace(/=([0-9A-F]{2})/g, (_, hex) => String.fromCharCode(parseInt(hex, 16))), 'latin1').toString()
}

/** Splits a message into its headers, plain text and HTML. */
function readMail({ to, raw }) {
  const [head, ...rest] = raw.split('\r\n\r\n')
  const headers = head.replace(/\r\n\s+/g, ' ')
  const boundary = headers.match(/boundary="([^"]+)"/)?.[1]
  const part = (type) => {
    const found = rest.join('\r\n\r\n').split(`--${boundary}`).find((p) => p.includes(`Content-Type: ${type}`))
    const [top, ...body] = found.split('\r\n\r\n')
    return decode(body.join('\r\n\r\n'), top).replace(/\r\n/g, '\n').trim()
  }
  const subject = headers.match(/^Subject: (.*)$/m)[1].replace(/=\?UTF-8\?([QB])\?(.*?)\?=\s*/gi, (_, kind, s) => decode(s.replace(/_/g, ' '), kind.toUpperCase() === 'B' ? 'base64' : 'quoted-printable'))
  return { to, headers, subject, text: part('text/plain'), html: part('text/html') }
}

/** A mail server that keeps every message in `inbox`. */
export async function fakeMailServer() {
  const inbox = []
  const server = net.createServer((socket) => {
    const say = (line) => socket.write(`${line}\r\n`)
    let mail = { to: [] }
    let inMessage = false
    let waiting = ''
    say('220 mail.test')
    socket.on('error', () => {})
    socket.on('data', (chunk) => {
      waiting += chunk
      for (;;) {
        const end = waiting.indexOf(inMessage ? '\r\n.\r\n' : '\r\n')
        if (end < 0) return
        const said = waiting.slice(0, end)
        waiting = waiting.slice(end + (inMessage ? 5 : 2))
        if (inMessage) {
          inbox.push(readMail({ ...mail, raw: said }))
          mail = { to: [] }
          inMessage = false
          say('250 kept')
        } else if (/^DATA/i.test(said)) {
          inMessage = true
          say('354 go on')
        } else {
          const to = said.match(/^RCPT TO:<(.*)>/i)
          if (to) mail.to.push(to[1])
          say(/^QUIT/i.test(said) ? '221 bye' : '250 ok')
        }
      }
    })
  })
  const port = await listen(server)
  return { url: `smtp://127.0.0.1:${port}`, inbox, close: () => server.close() }
}

/** The fields Stripe takes when a payment is started. It refuses a request with any other. */
const KNOWN = ['mode', 'allowed_payment_method_types', 'client_reference_id', 'customer_email', 'line_items', 'payment_intent_data', 'expires_at', 'success_url', 'cancel_url']

/**
 * Stripe's payment page and the few calls the site makes. Like the real one it signs its
 * webhooks, sends one for a refund made through the API, and refuses to refund twice. `endpoint`
 * is the public address its webhook is set to, and `webhook` is where that reaches the site.
 */
export async function fakeStripe({ secret, webhook, endpoint = webhook, events = WEBHOOK_EVENTS, ready = true }) {
  const sessions = new Map()
  const { webhooks } = stripeClient('sk_test_x')
  const tell = async (type, object) => {
    const payload = JSON.stringify({ id: `evt_${Math.random()}`, object: 'event', type, data: { object } })
    const res = await fetch(webhook(), { method: 'POST', body: payload, headers: { 'stripe-signature': webhooks.generateTestHeaderString({ payload, secret }) } })
    if (!res.ok) throw new Error(`The site answered ${res.status} to ${type}`)
  }
  /** Stripe does not wait for the site to answer, and tries again later if it doesn't. */
  const mention = (type, object) => { tell(type, object).catch(() => {}) }
  const publicView = ({ total: _t, refunded: _r, back: _b, next: _n, ...session }) => session

  const calls = {
    'GET /v1/account': () => [200, { id: 'acct_1', object: 'account', charges_enabled: ready }],
    'GET /v1/webhook_endpoints': () => [200, { object: 'list', has_more: false, data: [{ id: 'we_1', object: 'webhook_endpoint', url: endpoint(), status: 'enabled', enabled_events: events }] }],
    'POST /v1/payment_intents': (_, form) => {
      const id = `cs_live_${sessions.size + 1}`
      sessions.set(id, { id, payment_intent: `pi_${id}`, total: Number(form.get('amount')), client_reference_id: form.get('metadata[order]'), refunded: false })
      return [200, { id: `pi_${id}`, object: 'payment_intent', status: 'succeeded', latest_charge: `ch_${id}` }]
    },
    'GET /v1/charges/ch_:id': (session) => [200, { id: `ch_${session.id}`, object: 'charge', refunded: session.refunded, metadata: { order: session.client_reference_id } }],
    'POST /v1/checkout/sessions': (_, form) => {
      const unknown = [...form.keys()].find((k) => !KNOWN.includes(k.split('[')[0]))
      if (unknown) return [400, { error: { type: 'invalid_request_error', code: 'parameter_unknown', message: `Received unknown parameter: ${unknown}` } }]
      const total = [...form].filter(([k]) => k.endsWith('[unit_amount]')).reduce((sum, [k, v]) => sum + Number(v) * Number(form.get(`${k.split('[price_data]')[0]}[quantity]`)), 0)
      const lasts = Number(form.get('expires_at')) - Date.now() / 1000
      if (total < 30 || lasts < 1800 || lasts > 86_400) return [400, { error: { type: 'invalid_request_error', message: 'Bad total or expiry' } }]
      const id = `cs_live_${sessions.size + 1}`
      const session = {
        id, object: 'checkout.session', url: `http://127.0.0.1:${port}/pay/${id}`, status: 'open', payment_status: 'unpaid', payment_intent: null,
        client_reference_id: form.get('client_reference_id'), customer_email: form.get('customer_email'), total, refunded: false, next: form.get('success_url'), back: form.get('cancel_url'),
      }
      sessions.set(id, session)
      return [200, publicView(session)]
    },
    'GET /v1/checkout/sessions/:id': (session) => [200, publicView(session)],
    'POST /v1/checkout/sessions/:id/expire': (session) => {
      if (session.status !== 'open') return [400, { error: { type: 'invalid_request_error', message: 'Only open sessions can be expired.' } }]
      session.status = 'expired'
      mention('checkout.session.expired', publicView(session))
      return [200, publicView(session)]
    },
    'POST /v1/refunds': (_, form) => {
      const session = [...sessions.values()].find((s) => s.payment_intent === form.get('payment_intent'))
      if (session.refunded) return [400, { error: { type: 'invalid_request_error', code: 'charge_already_refunded', message: 'Already refunded' } }]
      session.refunded = true
      mention('charge.refunded', { object: 'charge', refunded: true, payment_intent: session.payment_intent, metadata: { order: session.client_reference_id } })
      return [200, { id: 're_1', object: 'refund', status: 'succeeded' }]
    },
  }
  const server = http.createServer(async (req, res) => {
    let body = ''
    for await (const chunk of req) body += chunk
    const [path] = req.url.split('?')
    const id = path.match(/cs_live_\d+/)?.[0]
    const session = sessions.get(id)
    if (path.startsWith('/pay/')) {
      if (req.method === 'POST') {
        Object.assign(session, { status: 'complete', payment_status: 'paid', payment_intent: `pi_${id}` })
        await tell('checkout.session.completed', publicView(session))
        return res.writeHead(303, { location: session.next }).end()
      }
      return res.writeHead(200, { 'content-type': 'text/html' }).end(`<h1>£${(session.total / 100).toFixed(2)}</h1><p>${session.customer_email}</p><form method="post"><button>Pay</button></form><a href="${session.back}">Back</a>`)
    }
    const call = calls[`${req.method} ${path.replace(id, ':id')}`]
    if (!call) return res.writeHead(404, { 'content-type': 'application/json' }).end('{"error":{"message":"No such thing"}}')
    const allowed = !/rk_/.test(req.headers.authorization) || !['/v1/account', '/v1/webhook_endpoints'].includes(path)
    if (!allowed) return res.writeHead(403, { 'content-type': 'application/json' }).end('{"error":{"type":"invalid_request_error","message":"This key does not have the required permissions"}}')
    if (/bad/.test(req.headers.authorization)) return res.writeHead(401, { 'content-type': 'application/json' }).end('{"error":{"type":"invalid_request_error","message":"Invalid API Key provided"}}')
    const [status, answer] = call(session, new URLSearchParams(body))
    res.writeHead(status, { 'content-type': 'application/json' }).end(JSON.stringify(answer))
  })
  const port = await listen(server)
  return { options: { host: '127.0.0.1', port, protocol: 'http' }, sessions, close: () => server.close() }
}

/** A host's front door: takes https with a certificate made for the occasion, and says who is calling in Fly-Client-IP. */
export async function fakeHost({ port, to, folder }) {
  const [key, cert] = ['key.pem', 'cert.pem'].map((f) => join(folder, f))
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost', '-keyout', key, '-out', cert], { stdio: 'ignore' })
  const server = https.createServer({ key: readFileSync(key), cert: readFileSync(cert) }, (req, res) => {
    const passed = http.request({ host: 'localhost', port: to, path: req.url, method: req.method, headers: { ...req.headers, 'fly-client-ip': '203.0.113.7', 'x-forwarded-proto': 'https' } }, (answer) => {
      res.writeHead(answer.statusCode, answer.headers)
      answer.pipe(res)
    })
    passed.on('error', () => res.writeHead(502).end())
    req.pipe(passed)
  })
  await listen(server, port)
  return { url: `https://localhost:${port}`, close: () => { server.close(); server.closeAllConnections() } }
}
