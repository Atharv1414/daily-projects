import AllergyNote from '../components/AllergyNote.jsx'
import { OpenStatus, tel } from '../components/Layout.jsx'
import { CAFE } from '../lib/cafe.js'
import { clock, CLOSURES, DAY_NAMES, londonParts, WEEK } from '../lib/hours.js'

const FAQ = [
  ['Can I pre-order?', 'Yes, on WhatsApp. Build your order on this site and it writes the message for you, or message Saladoux directly.'],
  ['Can I eat in?', 'Yes. There are a few tables inside, and everything is also available to take away.'],
  ['Is there much for vegans?', 'Plenty. Salads are labelled (vg) for vegan and (gf) for gluten-free on the counter and on the menu here.'],
  ['Can I book a table?', 'It is a small space, so call or message before you come with a group.'],
]

export function formatDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })
}

export default function Visit() {
  const today = londonParts(new Date()).weekday
  return (
    <div className="page">
      <header className="page__head">
        <h1 tabIndex={-1}>Find us</h1>
        <p>{CAFE.street}, in Exeter city centre, a few minutes&rsquo; walk from the bus station and the High Street.</p>
      </header>
      <div className="detail">
        <div>
          <section className="card" aria-labelledby="hours-heading">
            <h2 id="hours-heading">Opening hours</h2>
            <OpenStatus />
            <table className="hours">
              <caption className="sr-only">Opening hours by day</caption>
              <tbody>
                {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                  <tr key={d} className={d === today ? 'hours__today' : undefined}>
                    <th scope="row">{DAY_NAMES[d]}{d === today ? <span className="sr-only"> (today)</span> : null}</th>
                    <td>{WEEK[d] ? `${clock(WEEK[d][0])} to ${clock(WEEK[d][1])}` : 'Closed'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <h3>Bank holidays</h3>
            <ul className="ticks ticks--plain">
              {CLOSURES.map((c) => <li key={c.from}>{c.from === c.to ? formatDate(c.from) : `${formatDate(c.from)} to ${formatDate(c.to)}`}: closed for {c.reason}</li>)}
            </ul>
          </section>
          <section className="faq" aria-labelledby="faq-heading">
            <h2 id="faq-heading">Questions</h2>
            {FAQ.map(([q, a]) => (
              <details key={q}><summary>{q}</summary><p>{a}</p></details>
            ))}
          </section>
        </div>
        <section className="card" aria-labelledby="find-heading">
          <h2 id="find-heading">Address</h2>
          <address className="address-block">Saladoux<br />{CAFE.street}<br />{CAFE.town} {CAFE.postcode}</address>
          <p className="button-row">
            <a className="button button--primary" href={CAFE.whatsapp}>WhatsApp for pre-orders</a>
            <a className="button" href={tel(CAFE.phone)}>Call {CAFE.phone}</a>
          </p>
          <figure className="map">
            <svg viewBox="0 0 320 220" role="img" aria-labelledby="map-title map-desc">
              <title id="map-title">Sketch map</title>
              <desc id="map-desc">Saladoux is on Paris Street, which runs between Sidwell Street and the High Street area, close to Exeter bus station.</desc>
              <path d="M10 60 L 310 40" className="map__road" />
              <path d="M40 210 L 200 20" className="map__road map__road--main" />
              <path d="M70 175 L 300 150" className="map__road" />
              <rect x="210" y="88" width="70" height="34" rx="6" className="map__place" />
              <text x="245" y="110" textAnchor="middle" className="map__label">Bus station</text>
              <circle cx="128" cy="112" r="11" className="map__pin" />
              <text x="142" y="132" className="map__label">Saladoux</text>
              <text x="64" y="100" className="map__label map__label--small" transform="rotate(-50 64 100)">Paris Street</text>
              <text x="200" y="38" className="map__label map__label--small">Sidwell Street</text>
              <text x="170" y="172" className="map__label map__label--small">High Street side</text>
            </svg>
            <figcaption>A sketch, not to scale. Search &ldquo;Saladoux Exeter&rdquo; in your maps app for directions.</figcaption>
          </figure>
          <AllergyNote />
        </section>
      </div>
    </div>
  )
}
