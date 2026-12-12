import FadeContent from '../components/bits/FadeContent.jsx'
import CityMap from '../components/CityMap.jsx'
import { km, pounds } from '../lib/format.js'
import { avoidedStreets, easiestRoute, PLACE_BY_ID, shortestRoute } from '../lib/kelderby.js'
import { priceFor, SIZES } from '../lib/pricing.js'
import { Link } from '../lib/router.jsx'

const HERO = { from: 'station', to: 'heights' }
const EXAMPLE = { from: 'station', to: 'brewery' }

export default function Home() {
  const route = easiestRoute(HERO.from, HERO.to)
  const shortest = shortestRoute(HERO.from, HERO.to)
  const easy = easiestRoute(EXAMPLE.from, EXAMPLE.to)
  const van = shortestRoute(EXAMPLE.from, EXAMPLE.to)
  const vanPrice = priceFor(van.distance_m, van.climb_m, 'parcel', 4, 'scheduled')
  const ourPrice = priceFor(easy.distance_m, easy.climb_m, 'parcel', 4, 'scheduled')

  return (
    <>
      <section className="hero">
        <div className="hero__copy">
          <p className="eyebrow">Rider-owned cargo bikes · Kelderby</p>
          <h1 tabIndex={-1}>Kelderby is steep. We ride it anyway.</h1>
          <p className="hero__lede">
            Same-day deliveries by cargo bike and trike, from the quay to the top of Ashby Heights. You pay for the
            distance and for every metre we climb, and we pick the street that is kindest to your load.
          </p>
          <div className="hero__actions">
            <Link to="/send" className="button button--primary">
              Get a price
            </Link>
            <Link to="/track" className="button button--quiet">
              Track a parcel
            </Link>
          </div>
        </div>
        <div className="hero__map">
          <CityMap route={route} shortest={shortest} pickup={HERO.from} dropoff={HERO.to} compact title="Map of Kelderby showing a route from Station Square up to Ashby Heights" />
          <p className="docket" aria-label="Example route">
            <span className="docket__route">
              {PLACE_BY_ID[HERO.from].name} <span aria-hidden="true">→</span> {PLACE_BY_ID[HERO.to].name}
            </span>
            <span className="docket__figures">
              {km(route.distance_m)} · {route.climb_m} m up · avoids {avoidedStreets(route, shortest).join(' and ')}
            </span>
          </p>
        </div>
      </section>

      <FadeContent className="band band--climb" duration={0.6} threshold={0.15}>
        <div className="band__inner climb">
          <div>
            <p className="eyebrow">How we price</p>
            <h2>We charge for the climb, then ride round it when we can.</h2>
            <p>
              A van&rsquo;s satnav sends a parcel from {PLACE_BY_ID[EXAMPLE.from].name} to{' '}
              {PLACE_BY_ID[EXAMPLE.to].name} over Kirk Brow: {km(van.distance_m)} with {van.climb_m} m of climbing.
              Our routing counts every metre up as twelve metres on the flat, so we take {easy.streets.join(' and ')} instead:{' '}
              {km(easy.distance_m)}, but only {easy.climb_m} m up.
            </p>
          </div>
          <div>
          <dl className="compare">
            <div className="compare__row">
              <dt>Over Kirk Brow</dt>
              <dd>
                {km(van.distance_m)} · {van.climb_m} m up · <strong>{pounds(vanPrice.total_pence)}</strong>
              </dd>
            </div>
            <div className="compare__row compare__row--ours">
              <dt>Our route</dt>
              <dd>
                {km(easy.distance_m)} · {easy.climb_m} m up · <strong>{pounds(ourPrice.total_pence)}</strong>
              </dd>
            </div>
          </dl>
          <p className="compare__note">A 4 kg parcel on a scheduled slot, including VAT.</p>
          </div>
        </div>
      </FadeContent>

      <FadeContent className="band" duration={0.6} threshold={0.15}>
        <div className="band__inner">
          <p className="eyebrow">What fits</p>
          <h2>From a letter to a trailer of flour sacks</h2>
          <ul className="shelf">
            {Object.entries(SIZES).map(([key, s]) => (
              <li key={key} className={`shelf__item shelf__item--${key}`}>
                <span className="shelf__name">{s.label}</span>
                <span className="shelf__limit">up to {s.max_kg} kg</span>
                <span className="shelf__bike">{s.bike === 'trike' ? 'Cargo trike' : 'Any of our bikes'}</span>
                <span className="shelf__price">{s.surcharge_pence ? `+${pounds(s.surcharge_pence)}` : 'No surcharge'}</span>
              </li>
            ))}
          </ul>
        </div>
      </FadeContent>

      <FadeContent className="band band--owned" duration={0.6} threshold={0.15}>
        <div className="band__inner owned">
          <div>
            <p className="eyebrow">Who you are paying</p>
            <h2>Owned by the nine people who ride</h2>
            <p>
              Riders keep 72% of every delivery before VAT. The rest pays for the bikes, their repairs, insurance and
              the dispatch desk. Riders choose their own jobs from the board, and nobody is penalised for turning one
              down.
            </p>
            <Link to="/co-op" className="button button--quiet">
              See this week&rsquo;s numbers
            </Link>
          </div>
          <div className="split" role="img" aria-label="Pay split: 72% to the rider, 28% to the co-op">
            <span className="split__rider" style={{ flexBasis: '72%' }}>
              Rider 72%
            </span>
            <span className="split__coop" style={{ flexBasis: '28%' }}>
              Co-op 28%
            </span>
          </div>
        </div>
      </FadeContent>
    </>
  )
}
