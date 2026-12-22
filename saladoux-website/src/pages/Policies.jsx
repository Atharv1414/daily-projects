import { tel } from '../components/Layout.jsx'
import { CAFE } from '../lib/cafe.js'
import { businessLines } from '../lib/details.js'
import { useShop } from '../shop.jsx'

/**
 * The café's terms and privacy notice. Changing what the site does with an order or with someone's
 * details means changing this page, and the café agreeing to it again.
 */
export default function Policies() {
  const { live, cafe } = useShop()
  const phone = <a href={tel(cafe.phone)}>{cafe.phone}</a>
  const address = `${CAFE.street}, ${CAFE.town} ${CAFE.postcode}`
  const reach = cafe.email ? <>call {phone} or email <a href={`mailto:${cafe.email}`}>{cafe.email}</a></> : <>call {phone}</>
  return (
    <div className="wrap page page--narrow prose">
      <h1 tabIndex={-1}>Ordering terms and privacy</h1>
      {live ? null : <p className="message">A draft for Saladoux to read and agree. It isn’t in force, because this demo takes no real orders.</p>}

      <h2>Who you’re buying from</h2>
      <p>{live ? `${cafe.legalName}, trading as ${CAFE.name}` : `${CAFE.name} (the business’s registered name goes here)`}, {address}. To reach us, {reach}. {businessLines(cafe).join(' ')}</p>

      <h2>Ordering</h2>
      <p>Orders are for collection only, from {address}, at the time you choose. You pay online by card when you order. Prices are in pounds and include any VAT due.</p>
      <p>Your order is placed, and we have a contract, when your payment goes through and you see an order number. We email you a copy with everything you ordered and these terms.</p>

      <h2>Changing or cancelling</h2>
      <p>Call us on {phone} before we start making your order and we’ll change it, or cancel it and refund you in full. Once it’s being made we can’t cancel it, because fresh food can’t be sold again. For the same reason, the 14-day right to cancel that comes with most online orders doesn’t apply to food that spoils quickly.</p>
      <p>If we have to cancel, you get a full refund to the card you paid with.</p>

      <h2>Collecting late</h2>
      <p>We keep orders until we close that day. After that we can’t keep the food safely, and we can’t refund orders that weren’t collected.</p>

      <h2>If something’s wrong</h2>
      <p>What we sell has to match its description, be of satisfactory quality and be safe to eat. If it isn’t, tell us at the counter, or {reach}. We’ll replace it or refund you. Nothing here takes away your legal rights.</p>

      <h2>Allergies</h2>
      <p>The allergens in each dish’s ingredients are on the menu, at checkout and in your email. Everything is made in one small kitchen, so traces of any allergen are possible, and we can’t promise that a dish is free from them. If your allergy is serious, call us before you order.</p>

      <h2>Your details</h2>
      <p>{live ? cafe.legalName : 'The business behind Saladoux'} decides how your details are used, and is responsible for them.</p>
      <p>To order, we need your name, email address and phone number. We use them to make your order, send you a copy of it, and reach you if there’s a problem. The law calls this carrying out a contract. Without them we can’t take an online order, but you can always order at the counter.</p>
      <p>Telling us about an allergy is up to you. If you do, you’re agreeing to us using it to make your food safely, and we don’t use it for anything else. You can ask us to delete it at any time.</p>
      <p>We delete your name, email address, phone number and notes 30 days after you collect. Backup copies are gone a few weeks later. We keep what was ordered and paid, without your details, because tax law makes us keep sales records.</p>

      <h2>Who else sees them</h2>
      <ul>
        <li>Stripe takes your payment. It gets your email address and card details, and keeps its own record of the payment. We never see your card number.</li>
        <li>The companies that run this website’s server and send its emails hold your details for us, and can’t use them for anything else.</li>
      </ul>
      <p>Some of these companies may handle details outside the UK, under the safeguards that UK law requires. We don’t send marketing, and we don’t sell or share your details with anyone else.</p>

      <h2>What’s saved in your browser</h2>
      <p>Your order in progress, so that it’s there if you reload the page. There are no advertising or tracking cookies.</p>

      <h2>Your rights</h2>
      <p>You can ask to see your details, have them corrected or deleted, get a copy to take elsewhere, or object to how we use them. To do that, {reach}. If you’re unhappy with the answer, you can complain to the Information Commissioner’s Office at <a href="https://ico.org.uk/make-a-complaint/">ico.org.uk</a>.</p>
    </div>
  )
}
