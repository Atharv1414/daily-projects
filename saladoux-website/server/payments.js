// @ts-check
import Stripe from 'stripe'

/**
 * Two ways to pay behind one shape:
 *   start(order)   -> { ref, url } to send the customer to
 *   check(order)   -> { paid, intent } according to the provider
 *   close(order)   -> true once the customer can no longer pay
 *   refund(order)
 *
 * `npm run lint` checks this file against Stripe's own definitions, because Stripe drops fields
 * between versions and a request with an unknown field is refused.
 */

/** Stands in for a card payment when there is no Stripe key, so the whole journey can be shown. */
export const demoPayments = {
  mode: 'demo',
  start: async (order) => ({ ref: `demo_${order.id}`, url: `/pay/${order.token}` }),
  check: async () => ({ paid: false }),
  close: async () => true,
  refund: async (order) => {
    if (!order.payment_ref?.startsWith('demo_')) throw new Error('This order was paid through Stripe, which is not connected.')
  },
}

export const stripeClient = (key, options = {}) => new Stripe(key, { maxNetworkRetries: 2, timeout: 15_000, ...options })

const idOf = (thing) => (typeof thing === 'string' ? thing : thing?.id)

/** @param {Stripe} stripe */
export function stripePayments(stripe, { webhookSecret, publicUrl, live }) {
  const outcome = (session) => ({ paid: session.payment_status === 'paid', intent: idOf(session.payment_intent) })
  return {
    mode: live ? 'live' : 'test',
    async start(order) {
      const session = await stripe.checkout.sessions.create(
        {
          mode: 'payment',
          // Cards, Apple Pay and Google Pay settle at once. Slower methods could be paid after lunch.
          allowed_payment_method_types: ['card'],
          client_reference_id: order.id,
          customer_email: order.email,
          line_items: order.lines.map((l) => ({
            quantity: l.qty,
            price_data: {
              currency: 'gbp',
              unit_amount: l.each,
              product_data: { name: l.name, ...(l.salads.length ? { description: [...l.salads, ...l.toppings].join(', ').slice(0, 500) } : {}) },
            },
          })),
          // What the café sees beside the payment in Stripe, to match it to an order.
          payment_intent_data: { description: `Saladoux order to collect ${order.collect_date} at ${order.collect_time}`, metadata: { order: order.id } },
          // Stripe's minimum is 30 minutes. close() ends the session sooner, when our hold runs out.
          expires_at: Math.floor(Date.now() / 1000) + 31 * 60,
          success_url: `${publicUrl}/order/${order.token}`,
          cancel_url: `${publicUrl}/checkout?back=${order.token}`,
        },
        { idempotencyKey: `start-${order.id}` },
      )
      return { ref: session.id, url: session.url }
    },
    check: async (order) => outcome(await stripe.checkout.sessions.retrieve(order.payment_ref)),
    async close(order) {
      try {
        await stripe.checkout.sessions.expire(order.payment_ref)
        return true
      } catch {
        // Only an open session can be expired, so this one is already paid or already expired.
        return (await stripe.checkout.sessions.retrieve(order.payment_ref)).status === 'expired'
      }
    },
    /**
     * Gives the whole payment back. Stripe refuses to refund the same payment twice, so that counts
     * as done. No idempotency key: Stripe would repeat a failed answer for a day, and "try again" never could work.
     */
    async refund(order) {
      try {
        await stripe.refunds.create({ payment_intent: order.payment_intent })
      } catch (error) {
        if (error.code !== 'charge_already_refunded') throw error
      }
    },
    /** Reads a signed webhook. Returns { type, orderId } or { type, intent }, or null for events we ignore. */
    readWebhook(rawBody, signature) {
      const event = stripe.webhooks.constructEvent(rawBody, signature, webhookSecret)
      switch (event.type) {
        case 'checkout.session.completed': return { type: 'completed', orderId: event.data.object.client_reference_id, ...outcome(event.data.object) }
        case 'checkout.session.expired': return { type: 'expired', orderId: event.data.object.client_reference_id }
        // Also sent for part refunds, which leave the order standing.
        // The order id is on the payment too, which finds the order if this arrives before we hear it was paid.
        case 'charge.refunded': return event.data.object.refunded ? { type: 'refunded', intent: idOf(event.data.object.payment_intent), orderId: event.data.object.metadata?.order } : null
        case 'refund.failed': return { type: 'refund failed', intent: idOf(event.data.object.payment_intent) }
        default: return null
      }
    },
  }
}
/** What the webhook endpoint in Stripe has to be set to send. */
export const WEBHOOK_EVENTS = ['checkout.session.completed', 'checkout.session.expired', 'charge.refunded', 'refund.failed']
