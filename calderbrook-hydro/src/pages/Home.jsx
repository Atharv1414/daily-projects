import CountUp from '../components/bits/CountUp.jsx'
import SpotlightCard from '../components/bits/SpotlightCard.jsx'
import WeirScene from '../components/WeirScene.jsx'
import { CATEGORIES, GRANTS } from '../lib/fund.js'
import { flowOn, records } from '../lib/records.js'
import { formatDay } from '../lib/river.js'
import { OFFER, gbp } from '../lib/shares.js'

const SHOWCASE_DAY = '2025-12-18'

export default function Home() {
  const r = records()
  const day = flowOn(SHOWCASE_DAY)
  const latestGrants = [...GRANTS].sort((a, b) => b.year - a.year || b.id.localeCompare(a.id)).slice(0, 3)
  const raisedShare = OFFER.raised / OFFER.raising

  return (
    <>
      <section className="hero">
        <div className="hero__copy">
          <p className="eyebrow">Hebble Weir · River Calder · since 2019</p>
          <h1 className="hero__title">The river pays the town back.</h1>
          <p className="lead">
            A screw turbine beside an eighteenth-century mill weir, owned by the people of Hebbleford. It turns
            when the river can spare the water, never when the fish need it, and a share of every pound it
            earns goes to warm homes, the school and the river itself.
          </p>
          <div className="actions">
            <a className="button button--primary" href="#/shares">Read the 2027 share offer</a>
            <a className="button" href={`#/river?day=${SHOWCASE_DAY}`}>Watch the weir work</a>
          </div>
        </div>
        <div className="hero__scene">
          <WeirScene
            flow={day.q}
            caption={`${formatDay(day.date)}, from our gauge: ${day.q.toFixed(2)} m³/s in the river. Drag the river up and down on the River and power page.`}
          />
        </div>
      </section>

      <section className="figures" aria-labelledby="figures-title">
        <h2 id="figures-title" className="visually-hidden">The scheme in numbers</h2>
        <dl className="figures__list">
          <div className="figure">
            <dt>Electricity generated since 2019</dt>
            <dd><CountUp to={Math.round(r.mwh)} suffix=" MWh" /></dd>
          </div>
          <div className="figure">
            <dt>Paid into the community fund</dt>
            <dd><CountUp to={Math.round(r.fundIn)} prefix="£" /></dd>
          </div>
          <div className="figure">
            <dt>Typical homes’ worth of power last year</dt>
            <dd><CountUp to={Math.round(r.homes)} /></dd>
          </div>
          <div className="figure">
            <dt>Members, one vote each</dt>
            <dd><CountUp to={r.members} /></dd>
          </div>
        </dl>
      </section>

      <section className="how" aria-labelledby="how-title">
        <h2 id="how-title" className="section-title">How a weir becomes a power station</h2>
        <ol className="how__steps">
          <li>
            <h3>The weir holds the river back</h3>
            <p>Hebble Weir was built in 1784 to feed a fulling mill. It holds a 2.6 metre drop that has been tumbling uselessly over the stone for a century.</p>
          </li>
          <li>
            <h3>The river shares, the fish come first</h3>
            <p>Our licence from the Environment Agency keeps 0.35 m³/s in the river at all times and sends 0.15 m³/s down the fish pass. Only what is left over may turn the screw.</p>
          </li>
          <li>
            <h3>The screw turns slowly</h3>
            <p>Water fills the flights and its weight turns the screw at 12 to 26 revolutions a minute: slow enough for eels and fish to pass through unharmed. A gearbox and generator do the rest.</p>
          </li>
          <li>
            <h3>The school buys the power</h3>
            <p>Calder Valley High School takes most of the electricity through a private wire at a fixed price. The rest goes to the grid. 30% of the income goes straight to the fund.</p>
          </li>
        </ol>
      </section>

      <section className="offer-teaser" aria-labelledby="offer-title">
        <div>
          <p className="eyebrow">Open until 28 February 2027</p>
          <h2 id="offer-title" className="section-title">Share offer: a second screw</h2>
          <p>
            We are raising {gbp(OFFER.raising)} to add a second, smaller screw that can run in the summer low flows
            when the big one rests. Holdings from {gbp(OFFER.min)} to {gbp(OFFER.max)}, a target of 4% a year,
            and one member one vote however much you put in.
          </p>
          <a className="button button--primary" href="#/shares">Work out what a holding would do</a>
        </div>
        <div className="progress" role="group" aria-label="Share offer progress">
          <p className="progress__figure">{gbp(OFFER.raised)} <span>of {gbp(OFFER.raising)}</span></p>
          <div className="progress__track">
            <div className="progress__fill" style={{ width: `${Math.round(raisedShare * 100)}%` }} />
          </div>
          <p className="progress__note">{Math.round(raisedShare * 100)}% raised from 186 applications so far</p>
        </div>
      </section>

      <section aria-labelledby="fund-title">
        <div className="section-head">
          <h2 id="fund-title" className="section-title">Lately from the fund</h2>
          <a href="#/fund">Every grant since 2020</a>
        </div>
        <div className="cards">
          {latestGrants.map((g) => (
            <SpotlightCard as="article" key={g.id} className="card">
              <p className="card__meta">{CATEGORIES[g.category]} · {g.year}</p>
              <h3 className="card__title">{g.to}</h3>
              <p>{g.what}</p>
              <p className="card__amount">{gbp(g.amount)}</p>
            </SpotlightCard>
          ))}
        </div>
      </section>
    </>
  )
}
