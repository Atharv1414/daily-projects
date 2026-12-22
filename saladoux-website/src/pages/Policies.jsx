import { tel } from '../components/Layout.jsx'
import { CAFE } from '../lib/cafe.js'
import { PREP_MINUTES } from '../lib/slots.js'
import { useShop } from '../shop.jsx'

export default function Policies() {
  const { live } = useShop()
  const phone = <a href={tel(CAFE.phone)}>{CAFE.phone}</a>
  return (
    <div className="wrap page page--narrow prose">
      <h1 tabIndex={-1}>Ordering terms and privacy</h1>
      {live ? <p>Orders are with {CAFE.legalName}, trading as Saladoux, {CAFE.street}, {CAFE.town} {CAFE.postcode}. Email {CAFE.email}.</p> : <p className="message">A draft for Saladoux to read and agree. It isn’t in force, because this demo takes no real orders.</p>}

      <h2>Ordering</h2>
      <p>Your order is placed when your payment goes through and you see an order number. Prices include any VAT due. Food is made for the time you choose, with at least {PREP_MINUTES} minutes’ notice.</p>
      <h2>Changes and refunds</h2>
      <p>Call us on {phone} before we start making your order and we’ll change it, or cancel it and refund you in full. Once it’s being made we can’t cancel it, because the food can’t be sold again.</p>
      <p>If something is wrong with your order, tell us that day and we’ll replace it or refund you. If we have to cancel, you get a full refund. None of this affects your legal rights.</p>
      <h2>Late collection</h2>
      <p>We keep orders until we close that day. After that we can’t keep the food safely, and we can’t refund orders that weren’t collected.</p>
      <h2>Allergies</h2>
      <p>The allergens in each dish are listed on the menu and at checkout. Everything is made in one small kitchen, so traces are always possible. If your allergy is serious, call before ordering.</p>

      <h2>Your details</h2>
      <p>We ask for your name, phone number and any notes, so we can make your order and reach you if there’s a problem. Notes about allergies are only used to make your food safely.</p>
      <p>We delete your name, number and notes 30 days after you collect. We keep what was ordered and paid, without your details, for our accounts.</p>
      <p>Payments are handled by Stripe. We never see your card number. We don’t send marketing, and we don’t share your details with anyone else.</p>
      <h2>Cookies</h2>
      <p>There are no advertising or tracking cookies. Your order in progress is saved in your own browser so that it’s there if you reload the page.</p>
      <h2>Your rights</h2>
      <p>You can ask to see, correct or delete what we hold about you{live ? <> by emailing {CAFE.email}</> : null}. If you’re unhappy with the answer, you can complain to the Information Commissioner’s Office at <a href="https://ico.org.uk">ico.org.uk</a>.</p>
    </div>
  )
}
