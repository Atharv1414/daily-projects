import { Hours, OpenStatus } from '../components/Hours.jsx'
import { tel } from '../components/Layout.jsx'
import { CAFE } from '../lib/cafe.js'
import { CLOSURES, longDate, londonParts } from '../lib/hours.js'
import { BOWLS_PER_SLOT } from '../lib/slots.js'
import { useShop } from '../shop.jsx'

export const DIRECTIONS = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${CAFE.name}, ${CAFE.street}, ${CAFE.town} ${CAFE.postcode}`)}`

export default function Visit() {
  const today = londonParts(useShop().now).date
  const closures = CLOSURES.filter((c) => c.to >= today)
  return (
    <div className="wrap page">
      <header className="page__head">
        <h1 tabIndex={-1}>Find us</h1>
        <OpenStatus />
      </header>
      <div className="visit">
        <section aria-labelledby="address">
          <h2 id="address">Address</h2>
          <address className="visit__address">{CAFE.street}<br />{CAFE.town}<br />{CAFE.postcode}</address>
          <p>In the city centre, a few minutes’ walk from the High Street and the bus station.</p>
          <p className="actions">
            <a className="button" href={DIRECTIONS}>Get directions</a>
            <a className="button button--quiet" href={tel(CAFE.phone)}>Call {CAFE.phone}</a>
          </p>
        </section>
        <section aria-labelledby="hours">
          <h2 id="hours">Opening hours</h2>
          <Hours />
          {closures.length ? (
            <>
              <h3>Holidays</h3>
              <ul className="plain">{closures.map((c) => <li key={c.from}>Closed {longDate(c.from)}{c.to === c.from ? '' : ` to ${longDate(c.to)}`} ({c.reason})</li>)}</ul>
            </>
          ) : null}
        </section>
        <section className="visit__faq" aria-labelledby="faq">
          <h2 id="faq">Good to know</h2>
          <dl className="faq">
            <div><dt>Eating in</dt><dd>There are a few tables inside. It’s a small place, so lunchtimes get busy.</dd></div>
            <div><dt>Vegan and gluten-free</dt><dd>Salads are marked (vg) and (gf) on the counter, and the same way here.</dd></div>
            <div><dt>Allergies</dt><dd>Tell us before you order. Everything is made in one small kitchen, so we can’t promise that any dish is free from traces.</dd></div>
            <div><dt>Big orders</dt><dd>You can order up to {BOWLS_PER_SLOT} bowls for one time online. For more, call and we’ll plan it with you.</dd></div>
          </dl>
        </section>
      </div>
    </div>
  )
}
