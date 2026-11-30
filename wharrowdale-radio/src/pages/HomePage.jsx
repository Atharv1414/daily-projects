import { OnAirCard, UpNext } from '../components/OnAir.jsx'
import { Page } from '../components/Layout.jsx'
import TuningScale from '../components/TuningScale.jsx'
import { WEEK } from '../data/station.js'
import { useStationClock } from '../lib/hooks.js'
import { Link, useRouter } from '../lib/router.jsx'
import { onAirAt } from '../lib/schedule.js'
import { fromTuneParam, toTuneParam } from '../lib/time.js'

export default function HomePage() {
  const now = useStationClock()
  const { query, setQuery } = useRouter()
  const tuned = fromTuneParam(query.get('tune'))
  const value = tuned ?? now
  const live = tuned === null
  const broadcast = onAirAt(WEEK, value)

  return (
    <Page title="Listen" className="home">
      {(heading) => (
        <>
          <section className="hero">
            <div className="hero__text">
              <p className="hero__kicker">Community radio for the Wharrow valley</p>
              <h1 ref={heading} tabIndex={-1}>
                Run by the people you hear on it
              </h1>
              <p className="hero__lede">
                Ninety volunteers, one studio above a dyehouse, and a licence that says at least a quarter of our music has to come from round here. Turn the
                dial to see what’s on, any hour of the week.
              </p>
            </div>
            <OnAirCard broadcast={broadcast} minute={value} live={live} />
          </section>

          <section className="dial" aria-labelledby="dial-title">
            <div className="dial__head">
              <h2 id="dial-title" className="section-title">
                The dial
              </h2>
              {!live && (
                <button type="button" className="button button--quiet" onClick={() => setQuery({ tune: null })}>
                  Back to live
                </button>
              )}
            </div>
            <TuningScale week={WEEK} value={value} onChange={(minute) => setQuery({ tune: toTuneParam(minute) })} />
          </section>

          <div className="home__lower">
            <UpNext week={WEEK} minute={value} />
            <section className="callouts" aria-label="More from the station">
              <Link to="/schedule" className="callout callout--schedule">
                <span className="callout__title">The whole week</span>
                <span>Day by day, or every show at once, filtered by what you like.</span>
              </Link>
              <Link to="/get-involved" className="callout callout--volunteer">
                <span className="callout__title">Get on the radio</span>
                <span>Training on Tuesday nights. No experience needed, just turn up.</span>
              </Link>
              <Link to="/promises" className="callout callout--promises">
                <span className="callout__title">What we promise</span>
                <span>The speech, local music and live hours in our licence, worked out from this week’s schedule.</span>
              </Link>
            </section>
          </div>
        </>
      )}
    </Page>
  )
}
