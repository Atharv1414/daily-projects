import CountUp from '../components/bits/CountUp.jsx'
import FadeContent from '../components/bits/FadeContent.jsx'
import KilnDrawing from '../components/KilnDrawing.jsx'
import { cones, kilns, temperatureForCone } from '../lib/firing.js'
import { glazes } from '../lib/glazes.js'

export default function Studio({ onGo }) {
  const spread = temperatureForCone('6', 150) - temperatureForCone('6', 15)
  return (
    <div className="wrap">
      <section className="hero">
        <div>
          <p className="hero__kicker">Hebble Mill · open studio since 1998</p>
          <h1>A cone is not a temperature</h1>
          <p className="lede">
            Stillwater is a community pottery in the old carding shed: three kilns, forty members
            and a glaze room that never quite stays tidy. Everything here answers the question
            members actually ask — <em>what will my firing really do?</em>
          </p>
          <ul className="hero__figures">
            <li>
              <div>
                <CountUp to={cones.length} />
              </div>
              <span>cones in the rulebook</span>
            </li>
            <li>
              <div>
                <CountUp to={glazes.length} />
              </div>
              <span>glazes on the wall</span>
            </li>
            <li>
              <div>
                <CountUp to={spread} suffix=" °C" />
              </div>
              <span>between a slow and a fast cone 6</span>
            </li>
          </ul>
          <div className="button-row">
            <button type="button" className="button" onClick={() => onGo('planner')}>
              Plan a firing
            </button>
            <button type="button" className="button button--quiet" onClick={() => onGo('glazes')}>
              Open the glaze library
            </button>
          </div>
        </div>
        <div className="hero__art">
          <KilnDrawing />
        </div>
      </section>

      <FadeContent as="section" aria-labelledby="why">
        <h2 id="why">Why the planner exists</h2>
        <p>
          Cone 6 is 1,222 °C on the box. That figure assumes the last stretch of the firing climbs
          at 60 °C an hour. Climb at 150 °C an hour and the same cone needs{' '}
          <strong>{temperatureForCone('6', 150)} °C</strong>; crawl up at 15 °C an hour, or hold at
          the top, and it bends at <strong>{temperatureForCone('6', 15)} °C</strong>. Members who
          only watch the thermocouple get underfired glaze in a kiln that reached the right number.
        </p>
        <p>
          The planner integrates heat and time across your whole programme and tells you the cone
          you will actually earn, where the firing is risky, and how long it will take.
        </p>
      </FadeContent>

      <FadeContent as="section" aria-labelledby="kilns">
        <h2 id="kilns">The three kilns</h2>
        <div className="diary">
          {kilns.map((kiln) => (
            <article key={kiln.id} className="panel firing">
              <h3>{kiln.name}</h3>
              <p className="firing__when">{kiln.description}</p>
              <p>
                {kiln.capacity_litres} litres · rated to cone {kiln.max_cone}
              </p>
            </article>
          ))}
        </div>
      </FadeContent>

      <FadeContent as="section" aria-labelledby="how">
        <h2 id="how">How the studio runs</h2>
        <p>
          Bisque goes in on Mondays, glaze on Wednesdays and Thursdays, and Walter does a stoneware
          firing on Fridays when there is enough work for it. Book shelf space by the litre: a
          mug is about two, a dinner plate four, a tall vase eight. Pack the evening before, and
          write your member reference on the base in underglaze pencil.
        </p>
        <div className="button-row">
          <button type="button" className="button" onClick={() => onGo('diary')}>
            See the kiln diary
          </button>
        </div>
      </FadeContent>
    </div>
  )
}
