import FadeContent from '../components/bits/FadeContent.jsx'
import SpotlightCard from '../components/bits/SpotlightCard.jsx'
import WallProfile from '../components/WallProfile.jsx'
import { formatDay } from '../lib/booking.js'
import { CIRCUITS, LATEST_RESET, PROBLEMS, SECTIONS, circuitCounts, isNew } from '../lib/wall.js'

export default function Home() {
  const counts = circuitCounts(PROBLEMS)
  const fresh = PROBLEMS.filter(isNew).length
  const resetSections = SECTIONS.filter((s) => s.reset === LATEST_RESET)
  return (
    <>
      <section className="hero">
        <div className="hero__copy">
          <p className="eyebrow">Bouldering in a Victorian candle mill</p>
          <h1>Climb where they used to pour the candles.</h1>
          <p className="lede">
            Four walls from a friendly 80° slab to a 135° cave, {PROBLEMS.length} problems in six colour circuits, and a reset every week so there is always
            something new. No ropes, no harness, no experience needed.
          </p>
          <div className="actions">
            <a className="button button--primary" href="#/book">
              Book a session
            </a>
            <a className="button" href="#/wall">
              See what is on the wall
            </a>
          </div>
        </div>
        <div className="hero__art">
          <WallProfile />
        </div>
        <dl className="stats">
          <div>
            <dt>Problems up now</dt>
            <dd>{PROBLEMS.length}</dd>
          </div>
          <div>
            <dt>New this week</dt>
            <dd>{fresh}</dd>
          </div>
          <div>
            <dt>Wall sections</dt>
            <dd>{SECTIONS.length}</dd>
          </div>
          <div>
            <dt>Climbers per session</dt>
            <dd>60</dd>
          </div>
        </dl>
      </section>

      <FadeContent as="section" className="band" aria-labelledby="reset-title">
        <h2 id="reset-title">Fresh this week</h2>
        <p>
          The setters stripped and reset {resetSections.map((s) => s.name).join(' and ')} on {formatDay(LATEST_RESET)}. That is {fresh} new problems, from a
          first-day yellow to a black that nobody has flashed yet.
        </p>
        <a className="textlink" href="#/wall?fresh=1">
          Show only the new problems
        </a>
      </FadeContent>

      <section className="circuits" aria-labelledby="circuits-title">
        <h2 id="circuits-title">Six circuits, one for every day of your climbing life</h2>
        <p className="section-lede">Problems are graded by colour. Start on yellow; most regulars live somewhere between blue and red.</p>
        <ul className="circuits__grid">
          {CIRCUITS.map((c) => (
            <li key={c.id}>
              <SpotlightCard className="circuit" style={{ '--chip': c.colour }}>
                <span className="circuit__swatch" aria-hidden="true" />
                <h3>{c.name}</h3>
                <p className="circuit__grades">
                  Font {c.grades[0]} to {c.grades.at(-1)}
                </p>
                <p>
                  <a href={`#/wall?circuit=${c.id}`}>
                    {counts[c.id]} {c.name.toLowerCase()} problems<span className="visually-hidden"> on the wall map</span>
                  </a>
                </p>
              </SpotlightCard>
            </li>
          ))}
        </ul>
      </section>

      <FadeContent as="section" className="firsttime" aria-labelledby="first-title">
        <h2 id="first-title">Never climbed before?</h2>
        <ol className="steps">
          <li>
            <h3>Book an induction session</h3>
            <p>Twenty minutes with a coach on falling, the mats and wall etiquette. Weekdays at 10:00 and 18:00, weekends at 09:00 and 13:00.</p>
          </li>
          <li>
            <h3>Hire shoes at the desk</h3>
            <p>£4. They should feel snug, not painful. Chalk is free in the buckets by the Wave.</p>
          </li>
          <li>
            <h3>Start on yellow</h3>
            <p>Hands and feet on the same colour. Start holds are taped with an S; match both hands on the top hold, marked T, then climb down.</p>
          </li>
        </ol>
      </FadeContent>
    </>
  )
}
