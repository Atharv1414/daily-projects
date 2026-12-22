import { readConfig } from '../server/config.js'
import { start } from '../server/start.js'

/** The built site, starting at Tuesday 5 January 2027, 11.02am in Exeter, so every run sees the same day. Settings come from e2e/test.js. */
const { stripe, ...env } = JSON.parse(process.env.E2E)
const opened = Date.now()
const TUESDAY = new Date('2027-01-05T11:02:00Z').getTime()
await start({ ...readConfig({ NODE_ENV: 'production', DATABASE: ':memory:', ...env }), stripeOptions: stripe }, () => new Date(TUESDAY + Date.now() - opened))
