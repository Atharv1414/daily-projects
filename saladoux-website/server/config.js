import { isEmail } from '../src/lib/order.js'

/**
 * Settings from the environment, checked once at start-up so a bad deployment fails straight away
 * rather than on a customer's order.
 */
export const DEMO_PASSWORD = 'paris-street-demo'

const isWebAddress = (s) => URL.canParse(s) && /^https?:$/.test(new URL(s).protocol) && new URL(s).pathname === '/' && !/[?#]/.test(s)

export function readConfig(env = process.env) {
  const production = env.NODE_ENV === 'production'
  const port = Number(env.PORT || 5173)
  const config = {
    production,
    port,
    publicUrl: (env.PUBLIC_URL || `http://localhost:${port}`).replace(/\/$/, ''),
    database: env.DATABASE || 'data/saladoux.db',
    siteStatus: env.SITE_STATUS || 'concept',
    staffPassword: env.STAFF_PASSWORD || (production ? '' : DEMO_PASSWORD),
    stripeKey: env.STRIPE_SECRET_KEY || '',
    stripeWebhookSecret: env.STRIPE_WEBHOOK_SECRET || '',
    smtpUrl: env.SMTP_URL || '',
    mailFrom: env.MAIL_FROM || '',
    alertEmail: env.ALERT_EMAIL || '',
    clientIpHeader: (env.CLIENT_IP_HEADER || '').toLowerCase(),
    redirectFrom: (env.REDIRECT_FROM || '').toLowerCase().split(',').map((host) => host.trim()).filter(Boolean),
  }
  config.live = config.siteStatus === 'live'
  config.livePayments = /^(sk|rk)_live_/.test(config.stripeKey)
  config.secure = config.publicUrl.startsWith('https://')

  const problems = []
  const need = (ok, problem) => ok || problems.push(problem)
  need(['concept', 'live'].includes(config.siteStatus), 'SITE_STATUS must be "concept" or "live".')
  need(Number.isInteger(port) && port > 0 && port < 65536, 'PORT must be a port number.')
  need(isWebAddress(config.publicUrl), 'PUBLIC_URL must be the address of the site and nothing after it, like https://example.com.')
  need(config.redirectFrom.every((host) => /^[a-z0-9.-]+(:\d+)?$/.test(host) && host !== config.publicUrl.split('//')[1]), 'REDIRECT_FROM lists other host names, like www.example.com, and not the one in PUBLIC_URL.')
  need(!production || env.PUBLIC_URL, 'PUBLIC_URL is needed: customers come back to it after paying.')
  need(!config.live || config.secure, 'PUBLIC_URL must be the https address of the site.')
  need(!production || config.staffPassword.length >= 12, 'STAFF_PASSWORD must be at least 12 characters.')
  need(!(production || config.live) || config.staffPassword !== DEMO_PASSWORD, 'STAFF_PASSWORD is still the demo password, which anyone can read on GitHub.')
  need(!config.stripeKey || /^(sk|rk)_(test|live)_/.test(config.stripeKey), 'STRIPE_SECRET_KEY does not look like a Stripe secret key.')
  need(config.live || !config.livePayments, 'A concept site must not take real money. Use a Stripe test key, or none.')
  need(!config.stripeKey || !production || config.stripeWebhookSecret, 'STRIPE_WEBHOOK_SECRET is needed with a Stripe key.')
  need(!config.smtpUrl || (URL.canParse(config.smtpUrl) && /^smtps?:$/.test(new URL(config.smtpUrl).protocol)), 'SMTP_URL must look like smtps://user:password@mail.example.com:465, with any symbols in the password URL-encoded.')
  need(!config.smtpUrl || /@/.test(config.mailFrom), 'MAIL_FROM is needed with SMTP_URL: the address order emails come from.')
  need(!config.live || isEmail(config.alertEmail), 'ALERT_EMAIL is needed on a live site: the address to tell when something goes wrong.')
  if (problems.length) throw new Error(`Cannot start:\n- ${problems.join('\n- ')}`)
  return config
}
