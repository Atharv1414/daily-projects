import { isSamplePhone } from './cafe.js'
import { SLOT_MINUTES } from './slots.js'

/**
 * Everything that stands between this concept and Saladoux's real website. The owner's page and
 * the staff screen show this list, and the server refuses to start with SITE_STATUS=live while
 * anything is outstanding, so a sample price or an unknown allergen cannot reach a real customer.
 * `tab` is where the café settles it on the staff screen. The rest is set up with the hosting.
 */
export function launchChecks({ details, menu, env }) {
  const served = menu.filter((i) => i.status !== 'off')
  const food = served.filter((i) => i.kind !== 'size')
  const priced = served.filter((i) => i.price !== null)
  const noAllergens = food.filter((i) => i.allergens === null).length
  const samplePrices = priced.filter((i) => !i.priceConfirmed).length
  return [
    { id: 'allergens', tab: 'counter', label: 'Allergens for every dish', done: noAllergens === 0, detail: `${noAllergens} of ${food.length} dishes still need the kitchen to say which of the 14 allergens they contain. The law requires this before anyone can order online.` },
    { id: 'prices', tab: 'counter', label: 'Real prices', done: samplePrices === 0, detail: `${samplePrices} of ${priced.length} prices are samples. Open each one, correct it and save.` },
    { id: 'contact', tab: 'cafe', label: 'Phone, email and business name', done: !isSamplePhone(details.phone) && Boolean(details.email && details.legalName), detail: 'Customers have to be able to see who they’re paying and how to reach you. The phone number shown now is made up.' },
    { id: 'limits', tab: 'cafe', label: 'How much the kitchen can take', done: details.limitsConfirmed, detail: `A guess for now: ${details.bowlsPerTime} bowls every ${SLOT_MINUTES} minutes, with ${details.noticeMinutes} minutes’ notice, up to ${details.daysAhead} days ahead.` },
    { id: 'closures', tab: 'cafe', label: 'Holiday closing dates', done: details.closuresConfirmed, detail: 'Days you’ll be closed besides Sunday and Monday. Christmas and New Year’s Day are only a guess.' },
    { id: 'policies', tab: 'cafe', label: 'Ordering terms and privacy notice', done: Boolean(details.policiesAgreed), detail: 'Drafts are written. Read them, ask for any changes, then agree them.' },
    { id: 'payments', label: 'Stripe account', done: env.livePayments, detail: 'Card payments go straight to Saladoux’s own Stripe account.' },
    { id: 'emails', label: 'Order emails', done: env.mail, detail: 'Customers have to get their order in writing, so the site needs an email account to send from.' },
  ]
}
