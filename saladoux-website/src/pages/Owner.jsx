import { SLOT_MINUTES } from '../lib/slots.js'
import { Link } from '../router.jsx'
import { useShop } from '../shop.jsx'

/** For the café's owner: what the demo does, what is known about the café and what is still a guess. */
export default function Owner() {
  const { checks, cafe } = useShop()
  const left = checks.filter((c) => !c.done)
  return (
    <div className="wrap page owner">
      <header className="page__head">
        <h1 tabIndex={-1}>Hello, Saladoux</h1>
        <p className="lede">This is a working demo of a website for your counter. Customers build a bowl, choose a time and pay, and the order appears on a screen in your kitchen. You’re not signed up to anything, and it takes no real orders.</p>
      </header>

      <section aria-labelledby="try">
        <h2 id="try">Try it</h2>
        <ol className="owner__try">
          <li><b>Order lunch.</b> <Link to="/order">Build a bowl</Link>, choose a time and pretend to pay.</li>
          <li><b>See it arrive.</b> Open the <a href="/staff">staff screen</a> on a tablet or another tab, with the password I’ve given you. Mark the order as being made, then ready, and watch the customer’s page change.</li>
          <li><b>See what customers are sent.</b> After you pretend to pay, the order page has a link to the email they’d get.</li>
          <li><b>Run out of something.</b> On the staff screen, mark a salad as sold out. It stops being available straight away.</li>
        </ol>
      </section>

      <section aria-labelledby="needs">
        <h2 id="needs">What it needs from you to go live</h2>
        <p>{left.length ? `${left.length} of ${checks.length} things are left. The site won’t switch to live until they’re all done.` : 'Everything is ready.'} You fill in most of it yourself on the <a href="/staff">staff screen</a>, under Counter and Café. I set up the last two with you.</p>
        <ul className="checks">
          {checks.map((c) => <li key={c.id} className={c.done ? 'checks__done' : undefined}><h3>{c.label} <span className="checks__state">{c.done ? 'Done' : 'Needed'}</span></h3>{c.done ? null : <p>{c.detail}</p>}</li>)}
        </ul>
      </section>

      <section aria-labelledby="guess" className="owner__cols">
        <div>
          <h2 id="guess">What I took from your Instagram and Google page</h2>
          <ul>
            <li>Your name, address and opening hours</li>
            <li>Bowl sizes: small 2, medium 3 and large 5 salads</li>
            <li>Twelve salads, with your own (vg) and (gf) labels</li>
            <li>“We’ll do the veg” and “Salads aren’t just for summer”</li>
          </ul>
        </div>
        <div>
          <h2>What I guessed</h2>
          <ul>
            <li>Every price, and which teas and coffees you sell</li>
            <li>How much your kitchen can take: {cafe.bowlsPerTime} bowls every {SLOT_MINUTES} minutes, with {cafe.noticeMinutes} minutes’ notice</li>
            <li>Your Christmas closing dates</li>
            <li>How the bowls look: the pictures are drawings, not photos of your food</li>
          </ul>
        </div>
      </section>

      <section aria-labelledby="money">
        <h2 id="money">Who gets the money</h2>
        <p>You do. Card payments go straight from Stripe to your bank account. Stripe takes a fee from each payment, and its <a href="https://stripe.com/gb/pricing">current UK prices</a> are on its website. The site itself needs hosting and a web address, which you’d own.</p>
      </section>
    </div>
  )
}
