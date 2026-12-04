import { useEffect, useMemo, useState } from 'react'
import { DayChart, SunStudy } from '../components/SunStudy.jsx'
import { CostTable, StageChart } from '../components/Costs.jsx'
import { DESIGNS, SPECS, designById, specById } from '../data/designs.js'
import { neighboursOf, plotById } from '../data/plots.js'
import { SITE, STATUS_LABEL } from '../data/site.js'
import { configFromQuery, configToQuery } from '../lib/config.js'
import { estimate, formatGbp } from '../lib/costs.js'
import { replaceQuery } from '../lib/router.js'
import { useShortlist } from '../lib/shortlist.js'
import { dayOfYear, formatClock, fromDayOfYear, sunTimes } from '../lib/sun.js'
import { buildScene, dayProfile, designBoxes, fits } from '../lib/sunStudy.js'
import NotFound from './NotFound.jsx'

export const YEAR = 2027
const PRESETS = [['21 Mar', 3, 21], ['21 Jun', 6, 21], ['21 Sep', 9, 21], ['21 Dec', 12, 21]]
const dateLabel = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' })

function Footprint({ boxes }) {
  const u0 = Math.min(...boxes.map((b) => b.u))
  const u1 = Math.max(...boxes.map((b) => b.u + b.w))
  const v1 = Math.max(...boxes.map((b) => b.v + b.d))
  return (
    <svg viewBox={`${u0 - 1} -1 ${u1 - u0 + 2} ${v1 + 2}`} className="design__icon" aria-hidden="true">
      {boxes.map((b, i) => <rect key={i} x={b.u} y={b.v} width={b.w} height={b.d} />)}
    </svg>
  )
}

export default function PlotDetail({ id, query }) {
  const plot = plotById(id)
  const [config, setConfig] = useState(() => configFromQuery(query))
  const { has, toggle } = useShortlist()

  useEffect(() => {
    if (plot) replaceQuery(`/plots/${plot.id}`, configToQuery(config))
  }, [config, plot])

  const design = designById(config.d)
  const variant = design.variants[config.b]
  const spec = specById(config.s)
  const { month, day } = fromDayOfYear(YEAR, config.day)
  const scene = useMemo(() => (plot ? buildScene(plot, variant, config.turned, neighboursOf(plot)) : null), [plot, variant, config.turned])
  const profile = useMemo(() => (scene ? dayProfile(scene, SITE, YEAR, month, day) : null), [scene, month, day])
  const march = useMemo(() => (scene ? dayProfile(scene, SITE, YEAR, 3, 21) : null), [scene])
  const times = useMemo(() => sunTimes(YEAR, month, day, SITE.lat, SITE.lon), [month, day])

  if (!plot) return <NotFound />

  const update = (patch) => setConfig((c) => configFromQuery(configToQuery({ ...c, ...patch })))
  const fit = fits(plot, designBoxes(variant, config.turned))
  const budget = estimate(plot, design, config.b, spec.rate, config.turned, config.pv)
  const breShare = march.hours.length ? march.hours.filter((h) => h >= 2).length / march.hours.length : 0
  const saved = has(plot.id)
  const dateText = dateLabel.format(new Date(Date.UTC(YEAR, month - 1, day)))

  return (
    <article className="plot-detail">
      <nav aria-label="Breadcrumb" className="crumbs mono"><a href="#/plots">Plots</a> / <span>Plot {plot.id}</span></nav>
      <header className="plot-detail__head">
        <div>
          <h1 tabIndex={-1}>Plot {plot.id}</h1>
          <p className={`status status--${plot.status}`}>{STATUS_LABEL[plot.status]}</p>
          {plot.note && <p className="lede">{plot.note}</p>}
        </div>
        <dl className="facts mono">
          <div><dt>Frontage</dt><dd>{plot.width} m</dd></div>
          <div><dt>Depth</dt><dd>{plot.depth} m</dd></div>
          <div><dt>Area</dt><dd>{plot.width * plot.depth} m²</dd></div>
          <div><dt>Garden faces</dt><dd>{plot.side === 'north' ? 'North' : 'South'} ({plot.gardenBearing}°)</dd></div>
          <div><dt>Plot price</dt><dd>{formatGbp(plot.price)}</dd></div>
        </dl>
        <button type="button" className="button button--quiet" aria-pressed={saved} onClick={() => toggle(plot.id)}>
          {saved ? 'Saved to shortlist' : 'Save to shortlist'}
        </button>
      </header>

      <section className="panel" aria-labelledby="choose">
        <h2 id="choose"><span className="mono step">1</span> Choose a house</h2>
        <fieldset className="designs">
          <legend>Pattern-book design</legend>
          {DESIGNS.map((d) => {
            const beds = d.variants[config.b] ? config.b : Number(Object.keys(d.variants)[0])
            return (
              <label key={d.id} className={`design${config.d === d.id ? ' is-on' : ''}`}>
                <input type="radio" name="design" value={d.id} checked={config.d === d.id} onChange={() => update({ d: d.id })} />
                <Footprint boxes={d.variants[beds].boxes} />
                <span className="design__name">{d.name}</span>
                <span className="design__summary">{d.summary}</span>
              </label>
            )
          })}
        </fieldset>
        <div className="controls">
          <fieldset className="segmented">
            <legend>Bedrooms</legend>
            {Object.keys(design.variants).map((b) => (
              <label key={b}>
                <input type="radio" name="beds" value={b} checked={config.b === Number(b)} onChange={() => update({ b: Number(b) })} />
                <span>{b} bed · {design.variants[b].gia} m²</span>
              </label>
            ))}
          </fieldset>
          <fieldset className="specs">
            <legend>Specification</legend>
            {SPECS.map((s) => (
              <label key={s.id}>
                <input type="radio" name="spec" value={s.id} checked={config.s === s.id} onChange={() => update({ s: s.id })} />
                <span><strong>{s.name}</strong> <span className="mono">£{s.rate.toLocaleString('en-GB')}/m²</span><br /><small>{s.note}</small></span>
              </label>
            ))}
          </fieldset>
          <div className="controls__more">
            <label className="check">
              <input type="checkbox" checked={config.turned} onChange={(e) => update({ turned: e.target.checked })} />
              <span>Turn the house gable-end to the lane</span>
            </label>
            <label className="range">
              <span>Solar PV: <output className="mono">{config.pv} kWp</output></span>
              <input type="range" min="0" max={Math.floor(variant.maxKwp)} step="1" value={config.pv} onChange={(e) => update({ pv: Number(e.target.value) })} />
            </label>
          </div>
        </div>
        {!fit.ok && <p className="alert" role="alert">This layout breaks the design code on plot {plot.id}: {fit.reason} Try another design, fewer bedrooms or turning the house.</p>}
      </section>

      <section className="panel panel--sun" aria-labelledby="sun">
        <h2 id="sun"><span className="mono step">2</span> Sun study</h2>
        <p className="panel__intro">Shadows from your house, the neighbours' future houses, fences and the rear hedge, worked out from the sun's real position over Harrowfield Lane. Each square is a square metre of garden.</p>
        <div className="sun-grid">
          <div className="sun-grid__plan">
            <SunStudy scene={scene} site={SITE} year={YEAR} month={month} day={day} minute={config.t} />
          </div>
          <div className="sun-grid__controls">
            <div className="presets" role="group" aria-label="Date">
              {PRESETS.map(([label, m, d]) => (
                <button key={label} type="button" className="chip" aria-pressed={month === m && day === d} onClick={() => update({ day: dayOfYear(m, d, YEAR) })}>{label}</button>
              ))}
            </div>
            <label className="range">
              <span>Date: <output className="mono">{dateText}</output></span>
              <input type="range" min="1" max="365" value={config.day} onChange={(e) => update({ day: Number(e.target.value) })} />
            </label>
            <label className="range">
              <span>Time (UK clock): <output className="mono">{formatClock(config.t)}</output></span>
              <input type="range" min="0" max="1435" step="5" value={config.t} onChange={(e) => update({ t: Number(e.target.value) })} />
            </label>
            <DayChart profile={profile} minute={config.t} rise={times.rise} set={times.set} />
            <dl className="readouts">
              <div><dt>Sunrise · sunset</dt><dd className="mono">{formatClock(times.rise)} · {formatClock(times.set)}</dd></div>
              <div><dt>Garden, average sun on {dateText}</dt><dd className="mono">{profile.meanHours.toFixed(1)} h</dd></div>
              <div><dt>Terrace (4 m behind the house)</dt><dd className="mono">{profile.terraceHours.toFixed(1)} h</dd></div>
              <div>
                <dt>BRE garden test, 21 March</dt>
                <dd className={`mono verdict verdict--${breShare >= 0.5 ? 'pass' : 'fail'}`}>
                  {breShare >= 0.5 ? 'Passes' : 'Fails'}: {Math.round(breShare * 100)}% gets 2 h+
                </dd>
              </div>
            </dl>
          </div>
        </div>
      </section>

      <section className="panel" aria-labelledby="budget">
        <h2 id="budget"><span className="mono step">3</span> Budget</h2>
        <div className="budget">
          <CostTable estimate={budget} />
          <div className="budget__side">
            <p className="callout"><strong>{formatGbp(budget.cilSaving)}</strong> Community Infrastructure Levy you won't pay if you claim the self-build exemption before work starts.</p>
            {config.pv > 0 && (
              <p className="callout">
                <strong>{budget.pv.kwh.toLocaleString('en-GB')} kWh a year</strong> from {config.pv} kWp on the best roof slope
                ({Math.round(budget.pv.factor * 100)}% of an ideal south roof), worth about {formatGbp(budget.pv.saving)} a year.
              </p>
            )}
            <p className="mono small">About {formatGbp(budget.perM2)} per m² all in. VAT: new homes are zero-rated.</p>
          </div>
        </div>
        <StageChart stages={budget.stages} />
      </section>

      <div className="cta">
        {plot.status === 'sold'
          ? <p>Plot {plot.id} is sold. You can still run the sun study, or <a href="#/plots?status=available">see the plots still available</a>.</p>
          : <a className="button" href={`#/enquire?plot=${plot.id}&d=${config.d}&b=${config.b}`}>Enquire about plot {plot.id}</a>}
      </div>
    </article>
  )
}
