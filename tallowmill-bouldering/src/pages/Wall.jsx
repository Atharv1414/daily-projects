import { useEffect, useMemo, useState } from 'react'
import WallMap from '../components/WallMap.jsx'
import { formatDay, londonToday } from '../lib/booking.js'
import { KINDS, addTick, loadTicks, saveTicks } from '../lib/logbook.js'
import { replaceQuery } from '../lib/router.js'
import { ALL_STYLES, CIRCUITS, PROBLEMS, SECTIONS, circuitById, circuitCounts, filterProblems, isNew, sectionById } from '../lib/wall.js'

export default function Wall({ query }) {
  const [filters, setFilters] = useState(() => ({
    section: sectionById(query.section) ? query.section : '',
    circuit: circuitById(query.circuit) ? query.circuit : '',
    style: ALL_STYLES.includes(query.style) ? query.style : '',
    fresh: query.fresh === '1',
    q: query.q ?? '',
  }))
  const [selected, setSelected] = useState(query.problem ?? '')
  const [ticks, setTicks] = useState(loadTicks)
  const [notice, setNotice] = useState('')

  const shown = useMemo(() => filterProblems(PROBLEMS, filters), [filters])
  const counts = useMemo(() => circuitCounts(filterProblems(PROBLEMS, { ...filters, circuit: '' })), [filters])
  const problem = shown.find((p) => p.id === selected) ?? null

  useEffect(() => {
    replaceQuery('/wall', { ...filters, fresh: filters.fresh ? '1' : '', problem: problem?.id })
  }, [filters, problem])

  const set = (key, value) => setFilters((f) => ({ ...f, [key]: value }))
  const today = londonToday()
  const todays = problem ? ticks.find((t) => t.problem === problem.id && t.date === today) : null

  const log = (kind) => {
    const next = addTick(ticks, { problem: problem.id, kind, date: today })
    setTicks(next)
    const saved = saveTicks(next)
    setNotice(saved ? `Logged ${problem.name} as ${KINDS.find((k) => k.id === kind).label.toLowerCase()} for today.` : 'Logged for now, but this browser will not let us save it.')
  }

  return (
    <div className="wallpage">
      <header className="pagehead">
        <p className="eyebrow">Updated every Monday</p>
        <h1>The wall</h1>
        <p className="lede">Every problem currently up, where it is and how hard. Pick one to see its holds in order. Links keep your filters, so you can send a problem to a friend.</p>
      </header>

      <form className="filters" aria-label="Filter problems" onSubmit={(e) => e.preventDefault()}>
        <fieldset className="chips">
          <legend>Circuit</legend>
          <label className={`chip ${filters.circuit === '' ? 'is-on' : ''}`}>
            <input type="radio" name="circuit" value="" checked={filters.circuit === ''} onChange={() => set('circuit', '')} />
            All
          </label>
          {CIRCUITS.map((c) => (
            <label key={c.id} className={`chip ${filters.circuit === c.id ? 'is-on' : ''}`} style={{ '--chip': c.colour }}>
              <input type="radio" name="circuit" value={c.id} checked={filters.circuit === c.id} onChange={() => set('circuit', c.id)} />
              <span className="chip__dot" aria-hidden="true" />
              {c.name} <span className="chip__count">{counts[c.id]}</span>
            </label>
          ))}
        </fieldset>
        <div className="filters__row">
          <label>
            Section
            <select value={filters.section} onChange={(e) => set('section', e.target.value)}>
              <option value="">Whole wall</option>
              {SECTIONS.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.angle}°)
                </option>
              ))}
            </select>
          </label>
          <label>
            Style
            <select value={filters.style} onChange={(e) => set('style', e.target.value)}>
              <option value="">Any style</option>
              {ALL_STYLES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
          <label>
            Search
            <input type="search" value={filters.q} placeholder="Name, setter or SL-03" onChange={(e) => set('q', e.target.value)} />
          </label>
          <label className="check">
            <input type="checkbox" checked={filters.fresh} onChange={(e) => set('fresh', e.target.checked)} />
            New this week only
          </label>
        </div>
      </form>

      <p className="resultcount" role="status">
        {shown.length === 0 ? 'No problems match these filters.' : `${shown.length} problem${shown.length === 1 ? '' : 's'} shown.`}
      </p>

      <div className="wallpage__map" tabIndex={0} role="region" aria-label="Wall map (scrolls sideways on small screens)">
        <WallMap problems={shown} selected={problem?.id} onSelect={setSelected} />
      </div>

      <div className="wallpage__grid">
        <section aria-labelledby="list-title" className="problemlist">
          <h2 id="list-title">Problems</h2>
          {shown.length === 0 ? (
            <div className="empty">
              <p>Nothing matches. Try another circuit, or clear the filters.</p>
              <button type="button" className="button" onClick={() => setFilters({ section: '', circuit: '', style: '', fresh: false, q: '' })}>
                Clear filters
              </button>
            </div>
          ) : (
            <ul>
              {shown.map((p) => (
                <li key={p.id}>
                  <button type="button" className={`problem ${p.id === problem?.id ? 'is-selected' : ''}`} aria-pressed={p.id === problem?.id} onClick={() => setSelected(p.id === selected ? '' : p.id)} style={{ '--chip': circuitById(p.circuit).colour }}>
                    <span className="problem__dot" aria-hidden="true" />
                    <span className="problem__id">{p.id}</span>
                    <span className="problem__name">{p.name}</span>
                    <span className="problem__grade">{p.grade}</span>
                    {isNew(p) && <span className="tag">new</span>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section aria-labelledby="detail-title" className="detail" aria-live="polite">
          {problem ? (
            <>
              <h2 id="detail-title">
                {problem.name} <span className="detail__id">{problem.id}</span>
              </h2>
              <dl className="facts">
                <div>
                  <dt>Grade</dt>
                  <dd>Font {problem.grade}</dd>
                </div>
                <div>
                  <dt>Circuit</dt>
                  <dd>{circuitById(problem.circuit).name}</dd>
                </div>
                <div>
                  <dt>Section</dt>
                  <dd>{sectionById(problem.section).name}</dd>
                </div>
                <div>
                  <dt>Holds</dt>
                  <dd>{problem.holds.length}</dd>
                </div>
                <div>
                  <dt>Set by</dt>
                  <dd>{problem.setter}</dd>
                </div>
                <div>
                  <dt>Set on</dt>
                  <dd>{formatDay(problem.set, 'short')}</dd>
                </div>
              </dl>
              <p>
                Style: {problem.styles.join(', ')}. Start with {problem.starts === 2 ? 'both hands on the two holds taped S' : 'both hands matched on the hold taped S'} and finish matched on T.
              </p>
              <fieldset className="tickbox">
                <legend>Log it for today</legend>
                {KINDS.map((k) => (
                  <button key={k.id} type="button" className={`button ${todays?.kind === k.id ? 'button--primary' : ''}`} aria-pressed={todays?.kind === k.id} onClick={() => log(k.id)}>
                    {k.label} <span className="button__help">{k.help}</span>
                  </button>
                ))}
              </fieldset>
              <p className="notice" role="status">
                {notice}
              </p>
            </>
          ) : (
            <>
              <h2 id="detail-title">Choose a problem</h2>
              <p>Pick one from the list to light up its holds on the wall, then log it when you have climbed it.</p>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
