import { useApi } from '../lib/api.js'
import { clock, day, dayOfMonth, plural, shortDay } from '../lib/format.js'
import { Link, useRouter } from '../lib/router.jsx'
import { portName, useShip } from '../lib/ship.js'

const KINDS = [['car', 'Car'], ['camper', 'Campervan'], ['lorry', 'Lorry']]

function DayStrip({ days, chosen, onChoose }) {
  return (
    <fieldset className="days">
      <legend>Day <span>The bar shows how full the car deck is</span></legend>
      <div className="days__row">
        {days.map((d) => (
          <label key={d.date} className="days__day">
            <input type="radio" name="day" checked={d.date === chosen} onChange={() => onChoose(d.date)} aria-label={`${day(d.date)}, deck ${d.deck_percent} per cent full`} />
            <span className="days__face" aria-hidden="true">
              <span className="days__bar"><i style={{ height: `${Math.max(3, d.deck_percent)}%` }} /></span>
              <b>{dayOfMonth(d.date)}</b>
              {shortDay(d.date)}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function Sailing({ sailing, query, ship }) {
  const full = Object.values(sailing.room_for).every((v) => !v)
  return (
    <li className={`sailing${sailing.open ? '' : ' sailing--closed'}`}>
      <p className="sailing__time">
        <strong>{clock(sailing.leaves)}</strong>
        <span>arrives {clock(sailing.arrives)}{sailing.calls_at.length === 3 && `, by way of ${portName(ship, sailing.calls_at[1])}`}</span>
      </p>
      <ul className="room" aria-label="Room for">
        {KINDS.map(([code, name]) => (
          <li key={code} className={sailing.room_for[code] ? 'room--yes' : 'room--no'}>
            {name}<span>{sailing.room_for[code] ? 'fits' : 'no room'}</span>
          </li>
        ))}
      </ul>
      <p className="sailing__seats">{plural(sailing.seats_left, 'seat')} left</p>
      {sailing.open ? (
        <Link className="button button--quiet" to={`/book?${query(sailing.code)}`}>
          {full ? 'Try yours' : 'Choose'}<span className="sr-only"> the {clock(sailing.leaves)} sailing</span>
        </Link>
      ) : (
        <p className="sailing__shut">Booking closed</p>
      )}
    </li>
  )
}

export function Sailings() {
  const { search, navigate } = useRouter()
  const { data: ship, error: shipError } = useShip()
  const query = new URLSearchParams(search)
  const ports = ship?.ports.map((p) => p.code) ?? []
  const from = ports.includes(query.get('from')) ? query.get('from') : 'KIL'
  const wanted = query.get('to')
  const to = ports.includes(wanted) && wanted !== from ? wanted : from === 'HES' ? 'HSK' : 'HES'
  const chosen = query.get('day') ?? ship?.today
  const busy = useApi('/busy')
  const list = useApi(ship ? `/sailings?day=${encodeURIComponent(chosen)}&origin=${from}&destination=${to}` : null)
  const change = (changes) => {
    const next = new URLSearchParams(search)
    next.set('day', chosen)
    Object.entries({ from, to, ...changes }).forEach(([k, v]) => next.set(k, v))
    navigate(`/sailings?${next}`, { replace: true })
  }
  const bookQuery = (code) => {
    const next = new URLSearchParams(search)
    next.delete('day')
    next.set('sailing', code)
    next.set('from', from)
    next.set('to', to)
    return next
  }
  const error = shipError ?? list.error
  return (
    <div className="page wrap">
      <h1 tabIndex={-1}>Sailings</h1>
      {ship && (
        <div className="route-pick">
          <label>From
            <select value={from} onChange={(e) => change(e.target.value === to ? { from: to, to: from } : { from: e.target.value })}>
              {ship.ports.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}
            </select>
          </label>
          <button type="button" className="swap" onClick={() => change({ from: to, to: from })}>Swap</button>
          <label>To
            <select value={to} onChange={(e) => change(e.target.value === from ? { from: to, to: from } : { to: e.target.value })}>
              {ship.ports.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}
            </select>
          </label>
        </div>
      )}
      {busy.data && <DayStrip days={busy.data.days} chosen={chosen} onChoose={(d) => change({ day: d })} />}
      {error && <p className="notice" role="alert">{error.message}</p>}
      {list.data && ship && (
        <section aria-live="polite">
          <h2 className="sailings__title">{day(list.data.day)}, {portName(ship, from)} to {portName(ship, to)}</h2>
          {list.data.sailings.length ? (
            <ul className="sailings">
              {list.data.sailings.map((s) => <Sailing key={s.code} sailing={s} query={bookQuery} ship={ship} />)}
            </ul>
          ) : (
            <p>No boats go that way on this day.</p>
          )}
          <p className="small">“Fits” is for an ordinary one. Choose a sailing to measure yours.</p>
        </section>
      )}
    </div>
  )
}
