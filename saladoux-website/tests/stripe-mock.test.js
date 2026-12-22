import { describe, expect, it } from 'vitest'
import { stripeClient, stripePayments } from '../server/payments.js'
import { preflight } from '../server/preflight.js'
import { readConfig } from '../server/config.js'

/**
 * Sends the site's requests to stripe-mock, Stripe's own stand-in, which refuses any field Stripe
 * does not know. CI runs it. To run it here:
 *   docker run --rm -p 12111:12111 stripe/stripe-mock
 *   STRIPE_MOCK=http://localhost:12111 npm test
 */
describe.skipIf(!process.env.STRIPE_MOCK)('Stripe’s own rules', () => {
  const at = new URL(process.env.STRIPE_MOCK ?? 'http://localhost')
  const options = { host: at.hostname, port: Number(at.port), protocol: 'http' }
  const stripe = stripeClient('sk_test_123', options)
  const payments = stripePayments(stripe, { webhookSecret: 'whsec_x', publicUrl: 'https://saladoux.test', live: false })
  const order = {
    id: 'order-1', token: 'token-1', email: 'priya@example.com', collect_date: '2027-01-05', collect_time: '12:00',
    lines: [{ name: 'Small bowl', salads: ['Sumac tomatoes'], toppings: ['Tofu'], qty: 2, each: 950 }, { name: 'Coffee', salads: [], toppings: [], qty: 1, each: 320 }],
  }

  it('accept how the site takes, checks, closes and refunds a payment', async () => {
    expect((await payments.start(order)).ref).toMatch(/^cs_/)
    await payments.check({ payment_ref: 'cs_test_1' })
    await payments.close({ payment_ref: 'cs_test_1' })
    await payments.refund({ payment_intent: 'pi_1' })
  })

  it('accept everything the pre-launch check asks', async () => {
    const report = await preflight(readConfig({ STRIPE_SECRET_KEY: 'sk_test_123', DATABASE: 'none.db' }), { stripeOptions: options, get: async () => new Response('{}') })
    expect(report.filter((r) => r.about === 'Stripe' && r.says.startsWith('This could not be checked'))).toEqual([])
  })

  it('would refuse a field Stripe has dropped', async () => {
    await expect(stripe.checkout.sessions.create({ mode: 'payment', made_up: 1 })).rejects.toThrow()
  })
})
