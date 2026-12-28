import { useMemo, useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import { Emblem } from '../components/DanceFloor.jsx'
import EnergyCurve from '../components/EnergyCurve.jsx'
import { DANCES, findDance } from '../dance/dances.js'
import { MOODS, advice, optionsOf, readPlan, room, schedule, suggest, writePlan } from '../evening/planner.js'
import { Link, navigate, useLocation } from '../lib/router.jsx'

const SLIDERS = [
  { key: 'minutes', label: 'Dancing for', min: 45, max: 180, step: 15, show: (v) => `${Math.floor(v / 60) || ''}${v >= 60 ? 'h' : ''}${v % 60 ? ` ${v % 60}m` : ''}`.trim() },
  { key: 'guests', label: 'Guests', min: 8, max: 200, step: 2, show: (v) => `${v}` },
  { key: 'width', label: 'Clear floor, width', min: 4, max: 20, step: 1, show: (v) => `${v} m` },
  { key: 'length', label: 'Clear floor, length', min: 4, max: 30, step: 1, show: (v) => `${v} m` },
]

export default function Evening() {
  const { search } = useLocation()
  const plan = useMemo(() => readPlan(search), [search])
  const options = useMemo(() => optionsOf(plan), [plan])
  const suggested = useMemo(() => suggest(options), [options])
  const ids = plan.ids ?? suggested
  const own = plan.ids !== null
  const [said, setSaid] = useState('')

  const change = (values) => navigate(`/evening?${writePlan({ ...plan, ...values })}`, { replace: true })
  const order = (next, message) => {
    change({ ids: next })
    setSaid(message)
  }
  const move = (i, by) => {
    const next = [...ids]
    ;[next[i], next[i + by]] = [next[i + by], next[i]]
    order(next, `${findDance(ids[i]).name} is now number ${i + by + 1}.`)
  }

  const { items, minutes } = schedule(ids)
  const notes = advice(ids, options)
  const spare = DANCES.filter((d) => !ids.includes(d.id))
  const onFloor = ids.length ? Math.round(ids.reduce((s, id) => s + Math.min(plan.guests, room(findDance(id), options.hall).people), 0) / ids.length) : 0

  return (
    <div className="page evening">
      <header className="page__head">
        <h1>Plan your evening</h1>
        <p>
          Tell us about the room and the people. We put the easy dances first, a break in the middle, and nothing with the
          same shape twice in a row. Then change whatever you like.
        </p>
      </header>

      <form className="evening__room" onSubmit={(e) => e.preventDefault()}>
        {SLIDERS.map(({ key, label, show, ...range }) => (
          <label key={key} className="slide">
            <span>
              {label} <b>{show(plan[key])}</b>
            </span>
            <input type="range" {...range} value={plan[key]} aria-valuetext={show(plan[key])} onChange={(e) => change({ [key]: Number(e.target.value) })} />
          </label>
        ))}
        <fieldset className="moods">
          <legend>Mood</legend>
          {Object.entries(MOODS).map(([key, { label }]) => (
            <label key={key}>
              <input type="radio" name="mood" checked={plan.mood === key} onChange={() => change({ mood: key })} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      </form>

      <section className="evening__plan" aria-labelledby="order">
        <div className="evening__bar">
          <h2 id="order">{own ? 'Your running order' : 'What we suggest'}</h2>
          {own && (
            <button type="button" className="button button--quiet" onClick={() => order(null, 'Back to our suggestion.')}>
              Suggest again
            </button>
          )}
        </div>
        <p className="visually-hidden" role="status">
          {said}
        </p>

        {ids.length === 0 ? (
          <p className="empty">
            {own
              ? 'No dances yet. Add one from the list below.'
              : 'None of our dances fits this floor in this time. Try a little more room, or a little longer.'}
          </p>
        ) : (
          <>
            <EnergyCurve ids={ids} minutes={plan.minutes} />
            <ol className="order">
              {items.map((item) => {
                if (item.kind === 'break') {
                  return (
                    <li key="break" className="order__break">
                      Break, 25 minutes. Food comes out and the band sits down.
                    </li>
                  )
                }
                const { dance } = item
                const i = ids.indexOf(dance.id)
                const fits = room(dance, options.hall)
                return (
                  <li key={dance.id}>
                    <Emblem dance={dance} />
                    <div className="order__what">
                      <Link to={`/dances/${dance.id}`}>{dance.name}</Link>
                      <span>
                        {dance.minutes} minutes.{' '}
                        {fits.sets === 0
                          ? 'Does not fit this floor.'
                          : dance.open
                            ? `No sets, room for ${fits.people} people.`
                            : `${fits.sets} ${fits.sets === 1 ? 'set' : 'sets'}, up to ${fits.people} people dancing.`}
                      </span>
                    </div>
                    <div className="order__buttons">
                      <button type="button" disabled={i === 0} onClick={() => move(i, -1)} aria-label={`Move ${dance.name} earlier`}>
                        ↑
                      </button>
                      <button type="button" disabled={i === ids.length - 1} onClick={() => move(i, 1)} aria-label={`Move ${dance.name} later`}>
                        ↓
                      </button>
                      <button type="button" onClick={() => order(ids.filter((id) => id !== dance.id), `${dance.name} taken out.`)} aria-label={`Take out ${dance.name}`}>
                        ×
                      </button>
                    </div>
                  </li>
                )
              })}
            </ol>
          </>
        )}

        {spare.length > 0 && (
          <div className="spare">
            <h3>Add another</h3>
            {spare.map((d) => (
              <button key={d.id} type="button" onClick={() => order([...ids, d.id], `${d.name} added at the end.`)}>
                + {d.name}
              </button>
            ))}
          </div>
        )}
      </section>

      <aside className="evening__sum">
        <dl>
          <div>
            <dt>Minutes, with sit-downs</dt>
            <dd>
              <CountUp to={minutes} />
            </dd>
          </div>
          <div>
            <dt>On the floor at once, of {plan.guests}</dt>
            <dd>
              <CountUp to={onFloor} />
            </dd>
          </div>
        </dl>
        <h2>What our caller thinks</h2>
        {notes.length > 0 ? (
          <ul className="notes">
            {notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        ) : (
          <p>{ids.length ? 'I would happily call that.' : 'Give me something to work with.'}</p>
        )}
        <Link className="button" to={`/book?${writePlan({ ...plan, ids })}`}>
          Ask for a date with this plan
        </Link>
      </aside>
    </div>
  )
}
