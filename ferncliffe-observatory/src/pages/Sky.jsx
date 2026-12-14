import { useEffect, useMemo, useState } from 'react'
import MoonGlyph from '../components/MoonGlyph.jsx'
import SkyChart from '../components/SkyChart.jsx'
import { useNow } from '../lib/now.js'
import { replaceQuery } from '../lib/router.js'
import { compass, highlights, limitingMagnitude, nightSummary, skyAt } from '../lib/sky.js'
import { addDays, eveningInstant, formatDate, formatTime, isoDate, minutesLabel, parseIsoDate } from '../lib/time.js'

const MAX_T = 18 * 60
const clampT = (t) => Math.min(MAX_T, Math.max(0, Math.round(t / 15) * 15))

/** Reads ?date=YYYY-MM-DD&t=minutes-after-noon, falling back to tonight at 21:00. */
export function readSkyQuery(query, now) {
  const date = parseIsoDate(query.date) ? query.date : isoDate(now)
  const t = Number.isFinite(Number(query.t)) && query.t !== '' && query.t !== undefined ? clampT(Number(query.t)) : 9 * 60
  return { date, t, lines: query.lines !== '0', labels: query.labels !== '0' }
}

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

export default function Sky({ query }) {
  const now = useNow()
  const initial = readSkyQuery(query, now)
  const [date, setDate] = useState(initial.date)
  const [t, setT] = useState(initial.t)
  const [lines, setLines] = useState(initial.lines)
  const [labels, setLabels] = useState(initial.labels)
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    replaceQuery('/sky', { date, t, lines: lines ? undefined : '0', labels: labels ? undefined : '0' })
  }, [date, t, lines, labels])

  useEffect(() => {
    if (!playing) return undefined
    const id = setInterval(() => setT((v) => {
      if (v >= MAX_T) {
        setPlaying(false)
        return v
      }
      return v + 5
    }), 120)
    return () => clearInterval(id)
  }, [playing])

  const instant = useMemo(() => eveningInstant(date, t), [date, t])
  const sky = useMemo(() => skyAt(instant), [instant])
  const night = useMemo(() => nightSummary(date), [date])
  const list = highlights(sky)
  const limit = limitingMagnitude(sky)
  const wallTime = minutesLabel(12 * 60 + t)

  return (
    <div className="page sky-page">
      <header className="sky-page__head">
        <p className="eyebrow">Planisphere · calculated in your browser</p>
        <h1>The sky from Ferncliffe Moor</h1>
        <p className="lede">Pick an evening and drag the time. Positions are worked out from the date for our latitude, so the chart is right for anywhere in northern England.</p>
      </header>

      <div className="sky-page__grid">
        <div className="sky-page__chart">
          <SkyChart sky={sky} lines={lines} labels={labels} id="planisphere" size={520} />
        </div>

        <div className="sky-page__controls">
          <form className="controls" onSubmit={(e) => e.preventDefault()}>
            <div className="field">
              <label htmlFor="sky-date">Evening of</label>
              <input id="sky-date" type="date" value={date} onChange={(e) => parseIsoDate(e.target.value) && setDate(e.target.value)} />
              <div className="controls__row">
                <button type="button" className="button button--small" onClick={() => setDate(addDays(date, -1))}>Previous night</button>
                <button type="button" className="button button--small" onClick={() => setDate(addDays(date, 1))}>Next night</button>
              </div>
            </div>
            <div className="field">
              <label htmlFor="sky-time">Time <output htmlFor="sky-time" className="controls__time">{wallTime}</output></label>
              <input
                id="sky-time"
                type="range"
                min="0"
                max={MAX_T}
                step="15"
                value={t}
                aria-valuetext={`${wallTime}${t >= 12 * 60 ? ' the next morning' : ''}`}
                onChange={(e) => setT(Number(e.target.value))}
              />
              <div className="controls__scale" aria-hidden="true"><span>12:00</span><span>18:00</span><span>00:00</span><span>06:00</span></div>
              <div className="controls__row">
                <button type="button" className="button button--small" onClick={() => setT(clampT(t - 60))}>− 1 hour</button>
                <button type="button" className="button button--small" onClick={() => setT(clampT(t + 60))}>+ 1 hour</button>
                {!reducedMotion() && (
                  <button type="button" className="button button--small" aria-pressed={playing} onClick={() => setPlaying(!playing)}>
                    {playing ? 'Pause' : 'Play the night'}
                  </button>
                )}
                <button type="button" className="button button--small" onClick={() => { setDate(isoDate(now)); setT(9 * 60) }}>Tonight 21:00</button>
              </div>
            </div>
            <fieldset className="field field--inline">
              <legend>Show</legend>
              <label><input type="checkbox" checked={lines} onChange={(e) => setLines(e.target.checked)} /> Constellation lines</label>
              <label><input type="checkbox" checked={labels} onChange={(e) => setLabels(e.target.checked)} /> Names</label>
            </fieldset>
          </form>

          <section className="sky-facts" aria-labelledby="facts-title">
            <h2 id="facts-title">{formatDate(instant, { weekday: 'long', day: 'numeric', month: 'long' })}, {formatTime(instant)}</h2>
            <p className={`status status--${sky.darkness.replace(/ /g, '-')}`} role="status">{statusText(sky.darkness)}</p>
            <dl className="sky-facts__list">
              <div><dt>Sunset</dt><dd>{night.evening.sunset ? formatTime(night.evening.sunset) : '—'}</dd></div>
              <div><dt>Properly dark</dt><dd>{night.evening.astronomical ? `${formatTime(night.evening.astronomical)} to ${formatTime(night.morning.astronomical)}` : 'Not tonight: the Sun never gets 18° below the horizon'}</dd></div>
              <div><dt>Faintest stars you could see</dt><dd>magnitude {limit.toFixed(1)}</dd></div>
              <div className="sky-facts__moon">
                <dt>Moon</dt>
                <dd>
                  <MoonGlyph illumination={sky.moon.illumination} waxing={sky.moon.waxing} size={40} label={`${sky.moon.name}, ${Math.round(sky.moon.illumination * 100)}% lit`} />
                  <span>{sky.moon.name}, {Math.round(sky.moon.illumination * 100)}% lit, {sky.moon.alt > 0 ? `${Math.round(sky.moon.alt)}° up in the ${compass(sky.moon.az)}` : 'below the horizon'}</span>
                </dd>
              </div>
            </dl>
          </section>
        </div>
      </div>

      <section className="whats-up" aria-labelledby="up-title">
        <h2 id="up-title">What’s up {list.length > 0 ? `(${list.length})` : ''}</h2>
        {list.length === 0 ? (
          <p className="empty">Nothing bright is above the horizon at this time{sky.darkness === 'day' ? ': it is daytime. Try a time after sunset.' : '.'}</p>
        ) : (
          <div className="table-wrap" tabIndex={0} role="region" aria-label="Table of objects above the horizon">
            <table className="whats-up__table">
              <thead><tr><th scope="col">Object</th><th scope="col">Where to look</th><th scope="col">Height</th><th scope="col">Notes</th></tr></thead>
              <tbody>
                {list.map((o) => (
                  <tr key={o.label}>
                    <th scope="row">{o.label}</th>
                    <td>{compass(o.az)} ({Math.round(o.az)}°)</td>
                    <td>{Math.round(o.alt)}°</td>
                    <td>{o.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="hint">Height is degrees above the horizon: a fist held at arm’s length is about 10°.</p>
      </section>
    </div>
  )
}

function statusText(darkness) {
  return {
    day: 'Daylight: only the Moon and Venus would show.',
    'civil twilight': 'Civil twilight: the brightest planets and stars are appearing.',
    'nautical twilight': 'Nautical twilight: the constellations are filling in.',
    'astronomical twilight': 'Astronomical twilight: nearly dark, faint galaxies still hidden.',
    dark: 'Fully dark: the best time for faint galaxies and nebulae.',
  }[darkness]
}
