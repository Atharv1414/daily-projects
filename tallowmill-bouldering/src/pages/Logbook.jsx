import { useMemo, useState } from 'react'
import GradePyramid from '../components/GradePyramid.jsx'
import { formatDay } from '../lib/booking.js'
import { KINDS, loadTicks, pyramid, removeTick, saveTicks, summary, toCsv } from '../lib/logbook.js'
import { CIRCUITS, problemById } from '../lib/wall.js'

export default function Logbook() {
  const [ticks, setTicks] = useState(loadTicks)
  const [confirming, setConfirming] = useState(false)
  const stats = useMemo(() => summary(ticks), [ticks])
  const rows = useMemo(() => pyramid(ticks), [ticks])
  const byDay = useMemo(() => Object.entries(Object.groupBy(ticks, (t) => t.date)).sort(([a], [b]) => b.localeCompare(a)), [ticks])
  const csv = useMemo(() => `data:text/csv;charset=utf-8,${encodeURIComponent(toCsv(ticks))}`, [ticks])

  const update = (next) => {
    setTicks(next)
    saveTicks(next)
  }

  if (ticks.length === 0) {
    return (
      <div className="logbook">
        <header className="pagehead">
          <p className="eyebrow">Kept on this device</p>
          <h1>Your logbook</h1>
        </header>
        <div className="empty empty--big">
          <h2>Nothing logged yet</h2>
          <p>Open a problem on the wall and press Flash, Sent or Project. Your grade pyramid builds itself from there.</p>
          <a className="button button--primary" href="#/wall?circuit=yellow">
            Start with the yellow circuit
          </a>
        </div>
      </div>
    )
  }

  return (
    <div className="logbook">
      <header className="pagehead">
        <p className="eyebrow">Kept on this device</p>
        <h1>Your logbook</h1>
        <p className="lede">Your ticks stay in this browser. Nothing is uploaded. Download them as a spreadsheet whenever you like.</p>
      </header>

      <dl className="stats stats--compact">
        <div>
          <dt>Sessions</dt>
          <dd>{stats.sessions}</dd>
        </div>
        <div>
          <dt>Problems sent</dt>
          <dd>{stats.sends}</dd>
        </div>
        <div>
          <dt>Flashed</dt>
          <dd>{stats.flashes}</dd>
        </div>
        <div>
          <dt>Hardest send</dt>
          <dd>{stats.hardest ? `${stats.hardest.grade}` : 'none yet'}</dd>
        </div>
      </dl>

      <div className="logbook__grid">
        <section aria-labelledby="pyramid-title">
          <h2 id="pyramid-title">Grade pyramid</h2>
          {stats.sends > 0 ? <GradePyramid rows={rows} /> : <p>Only projects so far. Send one and it will appear here.</p>}
          <ul className="circuitbar">
            {CIRCUITS.map((c) => (
              <li key={c.id} style={{ '--chip': c.colour }}>
                <span className="chip__dot" aria-hidden="true" />
                {c.name}: {stats.byCircuit[c.id]}
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="history-title">
          <h2 id="history-title">History</h2>
          {byDay.map(([date, list]) => (
            <div key={date} className="day">
              <h3>{formatDay(date)}</h3>
              <ul>
                {list.map((t) => {
                  const p = problemById(t.problem)
                  return (
                    <li key={t.problem} className="tick">
                      <a href={`#/wall?problem=${p.id}`}>
                        {p.name} <span className="tick__meta">{p.id}, {p.grade}</span>
                      </a>
                      <span className={`tick__kind tick__kind--${t.kind}`}>{KINDS.find((k) => k.id === t.kind).label}</span>
                      <button type="button" className="linkbutton" onClick={() => update(removeTick(ticks, t))}>
                        Remove<span className="visually-hidden"> {p.name} on {formatDay(date)}</span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
          ))}
          <div className="actions">
            <a className="button" href={csv} download="tallowmill-logbook.csv">
              Download as CSV
            </a>
            {confirming ? (
              <span className="confirm" role="group" aria-label="Confirm clearing the logbook">
                Delete all {ticks.length} ticks from this browser?
                <button type="button" className="button button--danger" onClick={() => { update([]); setConfirming(false) }}>
                  Yes, clear it
                </button>
                <button type="button" className="button" onClick={() => setConfirming(false)}>
                  Keep them
                </button>
              </span>
            ) : (
              <button type="button" className="button" onClick={() => setConfirming(true)}>
                Clear logbook
              </button>
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
