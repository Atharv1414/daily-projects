import { useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import { DeckPlan } from '../components/DeckPlan.jsx'
import { VehicleFields } from '../components/VehicleFields.jsx'
import { Verdict } from '../components/Verdict.jsx'
import { useApi } from '../lib/api.js'
import { clock, day } from '../lib/format.js'
import { Link, useRouter } from '../lib/router.jsx'
import { useShip } from '../lib/ship.js'
import { readTrip, tripBody, tripErrors, writeTrip } from '../lib/trip.js'
import { useFit } from '../lib/useFit.js'

function TryIt({ ship, code }) {
  const { search, navigate } = useRouter()
  const [trip, setTrip] = useState(() => readTrip(search || '?vehicle=lorry', ship))
  const errors = tripErrors(trip, ship)
  const wrong = Object.keys(errors).length > 0
  const { fit, error, asking } = useFit(code, wrong ? null : tripBody({ ...trip, origin: 'KIL', destination: 'HES' }))
  const change = (next) => {
    setTrip(next)
    navigate(`/?${writeTrip(next)}`, { replace: true })
  }
  return (
    <>
      <div className="hero__deck">
        <div className="hero__ship">
          <DeckPlan
            spots={fit?.deck[0]}
            route={fit?.route ?? ['KIL', 'HES', 'HSK']}
            busy={asking}
            caption={fit && `${day(fit.leaves)}, the ${clock(fit.leaves)} from Kilvarra, as booked so far.`}
          />
        </div>
      </div>
      <div className="wrap hero__try">
        <VehicleFields trip={trip} errors={errors} onChange={change} />
        <div className="hero__answer">
          {error ? <p className="notice" role="alert">{error.message}</p> : <Verdict fit={fit} trip={trip} asking={asking} />}
          {fit && (
            <p className="free">
              <strong><CountUp key={fit.free_cm[0]} to={Math.max(0, fit.free_cm[0] / 100)} decimals={1} duration={0.7} trigger="load" /> m</strong>
              <span>of lane {fit.fits ? 'left after you' : 'still free, in pieces'}</span>
            </p>
          )}
          {fit?.fits ? (
            <Link className="button" to={`/book?${writeTrip({ ...trip, origin: 'KIL', destination: 'HES' }, { sailing: code })}`}>Book this crossing</Link>
          ) : (
            <Link className="button" to={`/sailings?${writeTrip(trip)}`}>Find one with room</Link>
          )}
        </div>
      </div>
    </>
  )
}

export function Home() {
  const { data: ship, error } = useShip()
  const tightest = useApi('/tightest')
  const problem = error ?? tightest.error
  return (
    <div className="home">
      <section className="hero">
        <div className="wrap hero__words">
          <h1 tabIndex={-1}>Will it fit?</h1>
          <p className="lead">
            Most ferries sell you a ticket and sort it out on the pier. Put your vehicle on ours first. If we
            say there is a place for it, there is.
          </p>
        </div>
        {problem && <p className="wrap notice" role="alert">{problem.message}</p>}
        {ship && tightest.data?.code && <TryIt ship={ship} code={tightest.data.code} />}
      </section>

      <section className="wrap ways" aria-labelledby="ways">
        <h2 id="ways">Two hops, three piers</h2>
        <div className="ways__list">
          <Link to="/sailings?from=KIL&to=HES" className="way">
            <span className="way__time">40 min</span>
            <span className="way__where">Kilvarra to Hestray</span>
            <span>Three boats out on weekdays and Saturdays, two on Sundays.</span>
          </Link>
          <Link to="/sailings?from=HES&to=HSK" className="way">
            <span className="way__time">35 min</span>
            <span className="way__where">Hestray to Outer Hesk</span>
            <span>The same boat, going on. Look left after ten minutes for the gannets.</span>
          </Link>
          <Link to="/sailings?from=KIL&to=HSK" className="way">
            <span className="way__time">1 h 25</span>
            <span className="way__where">All the way</span>
            <span>Stay aboard at Hestray while the near cars drive off around you.</span>
          </Link>
        </div>
      </section>

      <section className="wrap promise" aria-labelledby="promise">
        <h2 id="promise">A metre is not always a metre</h2>
        <div className="promise__text">
          <p>
            A deck can have thirteen metres free and still turn away a lorry of ten and a half. The metres are there,
            but in four pieces, two of them under a low ceiling.
          </p>
          <p>
            So we don’t count metres. Each time somebody asks, we park the whole ship again on paper, with
            everybody already booked, and look for a way to get you on.
          </p>
          <Link to="/deck">See how the deck is loaded</Link>
        </div>
      </section>
    </div>
  )
}
