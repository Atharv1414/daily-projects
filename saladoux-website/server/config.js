/**
 * Settings from the environment, checked once at start-up so a bad deployment fails straight away
 * rather than on a customer's order.
 */
export const DEMO_PASSWORD = 'paris-street-demo'

export function readConfig(env = process.env) {
  const production = env.NODE_ENV === 'production'
  const config = {
    production,
    port: Number(env.PORT ?? 5173),
    publicUrl: (env.PUBLIC_URL ?? `http://localhost:${env.PORT ?? 5173}`).replace(/\/$/, ''),
    database: env.DATABASE ?? 'data/saladoux.db',
    siteStatus: env.SITE_STATUS ?? 'concept',
    staffPassword: env.STAFF_PASSWORD ?? (production ? '' : DEMO_PASSWORD),
    stripeKey: env.STRIPE_SECRET_KEY ?? '',
    stripeWebhookSecret: env.STRIPE_WEBHOOK_SECRET ?? '',
    trustProxy: env.TRUST_PROXY === '1',
  }
  config.livePayments = /^(sk|rk)_live_/.test(config.stripeKey)

  const problems = []
  if (!['concept', 'live'].includes(config.siteStatus)) problems.push('SITE_STATUS must be "concept" or "live".')
  if (config.stripeKey && !/^(sk|rk)_(test|live)_/.test(config.stripeKey)) problems.push('STRIPE_SECRET_KEY does not look like a Stripe secret key.')
  if (config.siteStatus === 'concept' && config.livePayments) problems.push('A concept site must not take real money. Use a Stripe test key, or none.')
  if (config.stripeKey && production && !config.stripeWebhookSecret) problems.push('STRIPE_WEBHOOK_SECRET is needed with a Stripe key.')
  if (production && config.staffPassword.length < 12) problems.push('STAFF_PASSWORD must be at least 12 characters.')
  if (config.siteStatus === 'live' && config.staffPassword === DEMO_PASSWORD) problems.push('STAFF_PASSWORD is still the demo password.')
  if (config.siteStatus === 'live' && !config.publicUrl.startsWith('https://')) problems.push('PUBLIC_URL must be the https address of the site.')
  if (problems.length) throw new Error(`Cannot start:\n- ${problems.join('\n- ')}`)
  return config
}
