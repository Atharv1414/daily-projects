import { useEffect, useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import DailyChart from '../components/DailyChart.jsx'
import { api } from '../lib/api.js'
import { pounds } from '../lib/format.js'

const CASTLE_HILL_M = 92 // from the river to the keep

export default function Coop() {
  const [state, setState] = useState({ status: 'loading' })
  useEffect(() => {
    api('/stats')
      .then((stats) => setState({ status: 'ready', stats }))
      .catch((e) => setState({ status: 'error', message: e.message }))
  }, [])

  return (
    <div className="coop">
      <header className="page-head">
        <p className="eyebrow">The co-op</p>
        <h1 tabIndex={-1}>Who rides, and what it adds up to</h1>
        <p>These figures are calculated live from the delivery records each time you open the page.</p>
      </header>
      {state.status === 'loading' && <p className="muted">Counting deliveries…</p>}
      {state.status === 'error' && (
        <p className="inline-error" role="alert">
          {state.message}
        </p>
      )}
      {state.status === 'ready' && <Figures stats={state.stats} />}
    </div>
  )
}

function Figures({ stats }) {
  const t = stats.totals
  const tiles = [
    ['Deliveries since launch', t.deliveries, ''],
    ['Kilometres ridden', Math.round(t.distance_m / 1000), ' km'],
    ['Van CO₂e avoided', Math.round(t.co2e_g / 1000), ' kg'],
    ['Times up Castle Hill', Math.round(t.climb_m / CASTLE_HILL_M), ''],
  ]
  return (
    <>
      <ul className="tiles">
        {tiles.map(([label, value, suffix]) => (
          <li key={label} className="tile">
            <span className="tile__value">
              <CountUp to={value} separator="," suffix={suffix} duration={1.2} />
            </span>
            <span className="tile__label">{label}</span>
          </li>
        ))}
      </ul>
      <p className="muted coop__rates">
        {stats.on_time_rate !== null && <>Delivered inside the booked slot {Math.round(stats.on_time_rate * 100)}% of the time in the last four weeks. </>}
        {stats.median_minutes_between_drops !== null && <>A rider&rsquo;s median gap between drops this week: {stats.median_minutes_between_drops} minutes.</>}
      </p>

      <section className="panel" aria-labelledby="week-title">
        <h2 id="week-title">The last seven days</h2>
        <p className="muted">
          Between them the team climbed {stats.team_climb_m.toLocaleString('en-GB')} m. Pay shown is the riders&rsquo; 72%.
        </p>
        <table className="league">
          <thead>
            <tr>
              <th scope="col">Position</th>
              <th scope="col">Rider</th>
              <th scope="col">Bike</th>
              <th scope="col" className="num">
                Deliveries
              </th>
              <th scope="col" className="num">
                Climbed
              </th>
              <th scope="col" className="num">
                Pay
              </th>
            </tr>
          </thead>
          <tbody>
            {stats.leaderboard.map((r) => (
              <tr key={r.name}>
                <td>{r.position}</td>
                <th scope="row">{r.name}</th>
                <td>{r.bike === 'trike' ? 'Trike' : 'Two-wheeler'}</td>
                <td className="num">{r.deliveries}</td>
                <td className="num">{r.climb_m.toLocaleString('en-GB')} m</td>
                <td className="num">{pounds(r.pay_pence)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="muted">Equal deliveries share a position. It is a table, not a race: nobody is paid by rank.</p>
      </section>

      <section className="panel" aria-labelledby="daily-title">
        <h2 id="daily-title">Four weeks of deliveries</h2>
        <DailyChart daily={stats.daily} />
      </section>
    </>
  )
}
