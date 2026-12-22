import Stripe from 'stripe'

/**
 * Two ways to pay behind one shape:
 *   start(order)   -> { ref, url } to send the customer to
 *   check(order)   -> { paid, intent } according to the provider
 *   close(order)   -> true once the customer can no longer pay
 *   refund(order)
 */

/** Stands in for a card payment when there is no Stripe key, so the whole journey can be shown. */
export const demoPayments = {
  mode: 'demo',
  start: async (order) => ({ ref: `demo_${order.id}`, url: `/pay/${order.token}` }),
  check: async () => ({ paid: false }),
  close: async () => true,
  refund: async () => {},
}

export function stripePayments({ key, webhookSecret, publicUrl, live }, stripe = new Stripe(key, { maxNetworkRetries: 2, timeout: 15_000 })) {
  const outcome = (session) => ({ paid: session.payment_status === 'paid', intent: typeof session.payment_intent === 'string' ? session.payment_intent : session.payment_intent?.id })
  return {
    mode: live ? 'live' : 'test',
    async start(order) {
      const session = await stripe.checkout.sessions.create(
        {
          mode: 'payment',
          // Cards, Apple Pay and Google Pay settle at once. Slower methods could be paid after lunch.
          payment_method_types: ['card'],
          client_reference_id: order.id,
          line_items: order.lines.map((l) => ({
            quantity: l.qty,
            price_data: {
              currency: 'gbp',
              unit_amount: l.each,
              product_data: { name: l.name, ...(l.salads.length ? { description: [...l.salads, ...l.toppings].join(', ').slice(0, 500) } : {}) },
            },
          })),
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
    refund: (order) => stripe.refunds.create({ payment_intent: order.payment_intent }, { idempotencyKey: `refund-${order.id}` }),
    /** Reads a signed webhook. Returns { orderId, paid, intent }, or null for events we ignore. */
    readWebhook(rawBody, signature) {
      const event = stripe.webhooks.constructEvent(rawBody, signature, webhookSecret)
      if (!['checkout.session.completed', 'checkout.session.expired'].includes(event.type)) return null
      const session = event.data.object
      return { orderId: session.client_reference_id, expired: event.type === 'checkout.session.expired', ...outcome(session) }
    },
  }
}
