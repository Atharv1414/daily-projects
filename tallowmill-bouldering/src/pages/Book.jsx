import { useEffect, useRef, useState } from 'react'
import { MAX_CLIMBERS, bookableDays, bookingReference, formatDay, londonToday, pounds, quote, sessionsFor, validateBooking } from '../lib/booking.js'
import { replaceQuery } from '../lib/router.js'

const COUNTS = [
  { key: 'adults', label: 'Adults' },
  { key: 'concessions', label: 'Concessions', help: 'Students, over-65s, unwaged' },
  { key: 'juniors', label: 'Under 16s', help: 'Must climb with a booked adult' },
  { key: 'shoes', label: 'Shoe hire' },
  { key: 'firstTimers', label: 'First-timers needing an induction' },
]

const FIELD_ORDER = ['date', 'hour', 'adults', 'juniors', 'shoes', 'firstTimers', 'name', 'email', 'rules']

export default function Book({ query }) {
  const today = londonToday()
  const days = bookableDays(today)
  const [b, setB] = useState(() => ({
    date: days.includes(query.date) ? query.date : days[0],
    hour: query.slot ? Number(query.slot) : null,
    adults: 1,
    concessions: 0,
    juniors: 0,
    shoes: 0,
    firstTimers: 0,
    name: '',
    email: '',
    rules: false,
  }))
  const [errors, setErrors] = useState({})
  const [done, setDone] = useState(null)
  const summaryRef = useRef(null)
  const doneRef = useRef(null)
  const sessions = sessionsFor(b.date)

  useEffect(() => {
    if (!done) replaceQuery('/book', { date: b.date, slot: b.hour ?? '' })
  }, [b.date, b.hour, done])

  useEffect(() => {
    if (done) doneRef.current?.focus()
  }, [done])

  const set = (key, value) => setB((x) => ({ ...x, [key]: value }))
  const q = b.hour !== null ? quote(b) : null

  const submit = (e) => {
    e.preventDefault()
    const found = validateBooking(b, today)
    setErrors(found)
    if (Object.keys(found).length > 0) {
      requestAnimationFrame(() => summaryRef.current?.focus())
      return
    }
    // Nothing leaves the browser: a real centre would post this to its booking system.
    setDone({ ref: bookingReference(b), ...b, quote: quote(b) })
  }

  if (done) {
    return (
      <div className="book">
        <div className="confirmation" tabIndex={-1} ref={doneRef}>
          <p className="eyebrow">Booking reference {done.ref}</p>
          <h1>See you on the mats, {done.name.trim().split(' ')[0]}.</h1>
          <p className="lede">
            {formatDay(done.date)}, {String(done.hour).padStart(2, '0')}:00 to {String(done.hour + 2).padStart(2, '0')}:00. Pay {pounds(done.quote.total)} at the desk
            when you arrive. This is a demo: no email has been sent and no place has been held.
          </p>
          <a className="button" href="#/wall?circuit=yellow">
            Have a look at the wall first
          </a>
        </div>
      </div>
    )
  }

  const messages = FIELD_ORDER.filter((k) => errors[k]).map((k) => ({ key: k, text: errors[k] }))
  const describedBy = (key) => (errors[key] ? `${key}-error` : undefined)

  return (
    <div className="book">
      <header className="pagehead">
        <p className="eyebrow">Two-hour sessions, 60 climbers at a time</p>
        <h1>Book a session</h1>
        <p className="lede">Pick a day and a time, tell us who is coming, and pay at the desk. First visit? Choose a time marked induction.</p>
      </header>

      {messages.length > 0 && (
        <div className="errorsummary" role="alert" tabIndex={-1} ref={summaryRef}>
          <h2>
            There {messages.length === 1 ? 'is a problem' : `are ${messages.length} problems`} with the booking
          </h2>
          <ul>
            {messages.map((m) => (
              <li key={m.key}>
                <a href={`#/book`} onClick={(e) => { e.preventDefault(); document.getElementById(`field-${m.key}`)?.focus() }}>
                  {m.text}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}

      <form className="bookform" noValidate onSubmit={submit}>
        <fieldset>
          <legend>Day</legend>
          <div className="days">
            {days.map((d, i) => (
              <label key={d} className={`day-option ${b.date === d ? 'is-on' : ''}`}>
                <input id={i === 0 ? 'field-date' : undefined} type="radio" name="date" value={d} checked={b.date === d} onChange={() => setB((x) => ({ ...x, date: d, hour: null }))} />
                <span className="day-option__name">{d === today ? 'Today' : formatDay(d, 'short').split(' ')[0]}</span>
                <span className="day-option__date">{formatDay(d, 'short').split(' ').slice(1).join(' ')}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset aria-describedby={describedBy('hour')}>
          <legend>Session</legend>
          {errors.hour && <p id="hour-error" className="fielderror">{errors.hour}</p>}
          <div className="slots">
            {sessions.map((s, i) => (
              <label key={s.start} className={`slot ${b.hour === s.hour ? 'is-on' : ''} ${s.left === 0 ? 'is-full' : ''}`}>
                <input id={i === 0 ? 'field-hour' : undefined} type="radio" name="slot" value={s.hour} checked={b.hour === s.hour} disabled={s.left === 0} onChange={() => set('hour', s.hour)} />
                <span className="slot__time">
                  {s.start} to {s.end}
                </span>
                <span className="slot__left">{s.left === 0 ? 'Full' : `${s.left} ${s.left === 1 ? 'place' : 'places'} left`}</span>
                <span className="slot__tags">
                  {s.peak ? 'Peak' : 'Off-peak'}
                  {s.induction && ' · induction'}
                </span>
                <span className="slot__meter" aria-hidden="true" style={{ '--fill': `${Math.round(((60 - s.left) / 60) * 100)}%` }} />
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend>Who is climbing? (up to {MAX_CLIMBERS})</legend>
          <div className="counts">
            {COUNTS.map((c) => (
              <div key={c.key} className="count">
                <label htmlFor={`field-${c.key}`}>
                  {c.label}
                  {c.help && <span className="hint">{c.help}</span>}
                </label>
                <input
                  id={`field-${c.key}`}
                  type="number"
                  inputMode="numeric"
                  min="0"
                  max={MAX_CLIMBERS}
                  value={b[c.key]}
                  aria-invalid={errors[c.key] ? true : undefined}
                  aria-describedby={describedBy(c.key)}
                  onChange={(e) => set(c.key, Math.max(0, Math.min(99, Number.parseInt(e.target.value, 10) || 0)))}
                />
                {errors[c.key] && (
                  <p id={`${c.key}-error`} className="fielderror">
                    {errors[c.key]}
                  </p>
                )}
              </div>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend>Your details</legend>
          <div className="details">
            <label htmlFor="field-name">Name on the booking</label>
            <input id="field-name" autoComplete="name" value={b.name} aria-invalid={errors.name ? true : undefined} aria-describedby={describedBy('name')} onChange={(e) => set('name', e.target.value)} />
            {errors.name && <p id="name-error" className="fielderror">{errors.name}</p>}
            <label htmlFor="field-email">Email</label>
            <input id="field-email" type="email" autoComplete="email" value={b.email} aria-invalid={errors.email ? true : undefined} aria-describedby={describedBy('email')} onChange={(e) => set('email', e.target.value)} />
            {errors.email && <p id="email-error" className="fielderror">{errors.email}</p>}
          </div>
          <label className="check">
            <input id="field-rules" type="checkbox" checked={b.rules} aria-invalid={errors.rules ? true : undefined} aria-describedby={describedBy('rules')} onChange={(e) => set('rules', e.target.checked)} />
            Everyone in the booking has read the wall rules and climbs at their own risk
          </label>
          {errors.rules && <p id="rules-error" className="fielderror">{errors.rules}</p>}
        </fieldset>

        <aside className="basket" aria-labelledby="basket-title">
          <h2 id="basket-title">To pay at the desk</h2>
          {q ? (
            <>
              <ul>
                {q.lines.map((l) => (
                  <li key={l.label}>
                    <span>
                      {l.count} × {l.label}
                    </span>
                    <span>{pounds(l.count * l.each)}</span>
                  </li>
                ))}
              </ul>
              <p className="basket__total">
                <span>Total ({q.band === 'peak' ? 'peak' : 'off-peak'})</span>
                <strong>{pounds(q.total)}</strong>
              </p>
            </>
          ) : (
            <p>Choose a session to see the price.</p>
          )}
          <button type="submit" className="button button--primary">
            Confirm booking
          </button>
        </aside>
      </form>
    </div>
  )
}
