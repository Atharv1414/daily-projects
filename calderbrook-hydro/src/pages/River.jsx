import { useMemo } from 'react'
import { DurationChart, MonthBars } from '../components/Charts.jsx'
import WeirScene from '../components/WeirScene.jsx'
import { STATUS_TEXT, weirState } from '../lib/hydro.js'
import { records } from '../lib/records.js'
import { durationCurve, exceedance, formatDay, isoDay, qPercentile } from '../lib/river.js'
import { setQuery } from '../lib/router.js'

const fmt = (n, d = 2) => n.toLocaleString('en-GB', { minimumFractionDigits: d, maximumFractionDigits: d })

// The "any flow" slider runs on a log scale so the low flows that matter get most of its travel.
const Q_MIN = 0.2
const Q_MAX = 22
const toSlider = (q) => Math.round((Math.log(q / Q_MIN) / Math.log(Q_MAX / Q_MIN)) * 1000)
const fromSlider = (v) => Math.round(Q_MIN * (Q_MAX / Q_MIN) ** (v / 1000) * 100) / 100

export function readRiverQuery(query, flows) {
  const q = Number(query.q)
  if (query.q !== undefined && Number.isFinite(q) && q >= Q_MIN && q <= Q_MAX) return { mode: 'flow', flow: q, index: null }
  let index = flows.findIndex((f) => isoDay(f.date) === query.day)
  if (index < 0) index = flows.findIndex((f) => isoDay(f.date) === '2025-12-18')
  return { mode: 'day', flow: flows[index].q, index }
}

export default function River({ query }) {
  const { latest } = records()
  const flows = latest.flows
  const state = readRiverQuery(query, flows)
  const curve = useMemo(() => durationCurve(flows), [flows])
  const s = weirState(state.flow)
  const exceeded = exceedance(flows, state.flow)
  const day = state.index !== null ? flows[state.index] : null
  const selectedMonth = day ? isoDay(day.date).slice(0, 7) : null

  const setDay = (i) => setQuery('/river', { day: isoDay(flows[Math.max(0, Math.min(flows.length - 1, i))].date) })
  const setFlow = (q) => setQuery('/river', { q: q.toFixed(2) })

  return (
    <>
      <header className="page-head">
        <p className="eyebrow">River and power</p>
        <h1>What the river gives, day by day</h1>
        <p className="lead">
          Pick a day from the last hydrological year (October 2025 to September 2026), or set the river to any
          flow you like, and watch the weir share it out. Everything is worked out from the licence rules and
          the physics of the screw.
        </p>
      </header>

      <section className="explorer" aria-label="Weir explorer">
        <div className="explorer__controls">
          <fieldset className="control">
            <legend>A day from our records</legend>
            <label htmlFor="day-slider" className="control__value">{day ? formatDay(day.date) : 'Choose a day'}</label>
            <input
              id="day-slider"
              type="range"
              min="0"
              max={flows.length - 1}
              value={state.index ?? 0}
              onChange={(e) => setDay(Number(e.target.value))}
              aria-valuetext={day ? `${formatDay(day.date)}, ${fmt(day.q)} cubic metres per second` : 'no day chosen'}
            />
            <div className="control__steps">
              <button type="button" className="button button--small" onClick={() => setDay((state.index ?? 0) - 1)} disabled={state.index === 0}>Day before</button>
              <button type="button" className="button button--small" onClick={() => setDay((state.index ?? 0) + 1)} disabled={state.index === flows.length - 1}>Day after</button>
            </div>
          </fieldset>
          <fieldset className="control">
            <legend>Or any flow</legend>
            <label htmlFor="flow-slider" className="control__value">{fmt(state.flow)} m³/s</label>
            <input
              id="flow-slider"
              type="range"
              min="0"
              max="1000"
              value={toSlider(state.flow)}
              onChange={(e) => setFlow(fromSlider(Number(e.target.value)))}
              aria-valuetext={`${fmt(state.flow)} cubic metres per second`}
            />
            <p className="control__hint">Q95 low flow {fmt(qPercentile(flows, 95))} · median {fmt(qPercentile(flows, 50))} · Q10 high flow {fmt(qPercentile(flows, 10))}</p>
          </fieldset>
        </div>

        <div className="explorer__scene">
          <WeirScene flow={state.flow} />
          <p className={`status status--${s.status}`} role="status">{STATUS_TEXT[s.status]}</p>
        </div>

        <dl className="readout">
          <div><dt>In the river</dt><dd>{fmt(s.flow)} <span>m³/s</span></dd></div>
          <div><dt>Through the screw</dt><dd>{fmt(s.screw)} <span>m³/s</span></dd></div>
          <div><dt>Over the weir</dt><dd>{fmt(s.spill)} <span>m³/s</span></dd></div>
          <div><dt>Down the fish pass</dt><dd>{fmt(s.fish)} <span>m³/s</span></dd></div>
          <div><dt>Head</dt><dd>{fmt(s.head)} <span>m</span></dd></div>
          <div><dt>Power</dt><dd>{fmt(s.kw, 1)} <span>kW</span></dd></div>
          <div><dt>A day like this</dt><dd>{fmt(s.kw * 24, 0)} <span>kWh</span></dd></div>
          <div><dt>Flows this high or higher</dt><dd>{Math.round(exceeded * 100)}% <span>of days</span></dd></div>
        </dl>
      </section>

      <section className="split" aria-labelledby="fdc-title">
        <div>
          <h2 id="fdc-title" className="section-title">How often the river runs this high</h2>
          <p>
            Hydrologists describe a river by its flow-duration curve: sort a year of daily flows from highest to
            lowest and read off how often each flow is reached. The shaded band is where the screw can turn.
            Below it the river is too low to share; above it the screw is full and the rest spills.
          </p>
          <p>Last year the screw turned on <strong>{Math.round(latest.yield.runningShare * 100)}%</strong> of days and ran flat out on <strong>{Math.round(latest.yield.fullShare * 100)}%</strong>.</p>
        </div>
        <DurationChart curve={curve} flow={state.flow} exceeded={exceeded} />
      </section>

      <section className="split" aria-labelledby="months-title">
        <div>
          <h2 id="months-title" className="section-title">A winter machine</h2>
          <p>
            {fmt(latest.yield.mwh, 0)} MWh last year, a capacity factor of {Math.round(latest.yield.capacityFactor * 100)}% on a {fmt(latest.yield.peakKw, 0)} kW screw.
            Almost all of it comes between October and April, which is when the town needs it most. The
            second screw in the share offer is sized for the summer months, when this one mostly rests.
          </p>
        </div>
        <MonthBars months={latest.yield.months} selected={selectedMonth} />
      </section>
    </>
  )
}
