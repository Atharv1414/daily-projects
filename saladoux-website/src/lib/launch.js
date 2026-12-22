import { isSamplePhone } from './cafe.js'

/**
 * Everything that stands between this concept and Saladoux's real website. The owner's page shows
 * this list, and the server refuses to start with SITE_STATUS=live while anything is outstanding,
 * so a sample price or an unknown allergen cannot reach a real customer.
 */
export function launchChecks({ cafe, menu, env }) {
  const served = menu.filter((i) => i.status !== 'off')
  const food = served.filter((i) => i.kind !== 'size')
  const priced = served.filter((i) => i.price !== null)
  const noAllergens = food.filter((i) => i.allergens === null).length
  const samplePrices = priced.filter((i) => !i.priceConfirmed).length
  return [
    { id: 'allergens', label: 'Allergens for every dish', done: noAllergens === 0, detail: `${noAllergens} of ${food.length} dishes still need the kitchen to say which of the 14 allergens they contain. The law requires this before anyone can order online.` },
    { id: 'prices', label: 'Real prices', done: samplePrices === 0, detail: `${samplePrices} of ${priced.length} prices are samples. Set them on the staff screen.` },
    { id: 'phone', label: 'Phone number', done: !isSamplePhone(cafe.phone), detail: 'The number shown is a made-up one that reaches nobody.' },
    { id: 'closures', label: 'Holiday closing dates', done: cafe.closuresConfirmed, detail: 'Christmas and New Year’s Day are assumed.' },
    { id: 'business', label: 'Business name and email', done: Boolean(cafe.legalName && cafe.email), detail: 'Customers have to be able to see who they are paying and who holds their details.' },
    { id: 'policies', label: 'Ordering terms and privacy notice', done: cafe.policiesConfirmed, detail: 'Drafts are written. Saladoux needs to read them and agree the refund rules.' },
    { id: 'payments', label: 'Stripe account', done: env.livePayments, detail: 'Card payments go straight to Saladoux’s own Stripe account.' },
  ]
}
