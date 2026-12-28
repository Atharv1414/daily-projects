import { useEffect, useRef, useState } from 'react'
import { DISTANCES, NOTICE_DAYS, addDays, check, isTaken, longDate, nearestFree, pounds, quote, today } from '../booking/booking.js'
import { findDance } from '../dance/dances.js'
import { readPlan, writePlan } from '../evening/planner.js'
import { Link, useLocation } from '../lib/router.jsx'

const EMPTY = { date: '', hall: '', distance: '', name: '', email: '', notes: '' }
const LABELS = { date: 'Date', hall: 'Hall', distance: 'Distance', name: 'Your name', email: 'Email' }

function Field({ id, label, hint, error, children }) {
  return (
    <div className={`field${error ? ' field--wrong' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {hint && <p id={`${id}-hint`}>{hint}</p>}
      {error && (
        <p id={`${id}-error`} className="field__error">
          {error}
        </p>
      )}
      {children({
        id,
        'aria-invalid': error ? true : undefined,
        'aria-describedby': [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined,
      })}
    </div>
  )
}

export default function Book() {
  const { search } = useLocation()
  const plan = readPlan(search)
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [sent, setSent] = useState(null)
  const [attempts, setAttempts] = useState(0)
  const summary = useRef(null)
  const now = today()
  const earliest = addDays(now, NOTICE_DAYS)

  // Focus moves as part of showing the answer. A frame later could take it back from somebody who has
  // already followed a link to a field.
  useEffect(() => {
    if (attempts > 0) summary.current?.focus()
  }, [attempts])

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const pick = (date) => {
    setForm({ ...form, date })
    setErrors(({ date: _gone, ...rest }) => rest)
  }
  const submit = (e) => {
    e.preventDefault()
    const found = check(form, now)
    setErrors(found)
    setAttempts(attempts + 1)
    if (Object.keys(found).length > 0) return
    setSent({ ...form, price: quote({ ...form, ...plan }) })
    window.scrollTo(0, 0)
  }

  if (sent) {
    return (
      <div className="page book book--done">
        <h1 ref={summary} tabIndex={-1}>
          That would be a yes
        </h1>
        <p>
          We are free on {longDate(sent.date)}. If this were a real band, {sent.name} would now have an email at{' '}
          {sent.email} with a contract for {pounds(sent.price.total)} and a deposit of {pounds(sent.price.deposit)} to pay.
        </p>
        <p>It isn’t, so nothing was sent and nothing was saved.</p>
        <p>
          <Link to="/dances" className="button">
            Learn a dance while you wait
          </Link>
        </p>
      </div>
    )
  }

  const known = form.date && !check(form, now).date
  const price = known && form.distance ? quote({ ...form, ...plan }) : null
  const taken = form.date && form.date >= earliest && isTaken(form.date)
  const wrong = Object.entries(errors)

  return (
    <div className="page book">
      <header className="page__head">
        <h1>Ask for a date</h1>
        <p>You see the full price before you ask. A caller, the sound system and two hours of dancing are always in it.</p>
      </header>

      <form className="book__form" onSubmit={submit} noValidate>
        {wrong.length > 0 && (
          <div className="wrong" ref={summary} tabIndex={-1} role="alert">
            <h2>{wrong.length === 1 ? 'One thing to fix' : `${wrong.length} things to fix`}</h2>
            <ul>
              {wrong.map(([key, message]) => (
                <li key={key}>
                  <a
                    href={`#${key}`}
                    onClick={(e) => {
                      e.preventDefault()
                      document.getElementById(key)?.focus()
                    }}
                  >
                    {LABELS[key]}: {message}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        )}
        <Field id="date" label="Date of your event" hint={`From ${longDate(earliest)}.`} error={errors.date}>
          {(props) => <input type="date" min={earliest} value={form.date} onChange={set('date')} {...props} />}
        </Field>
        {taken && (
          <div className="taken" role="status">
            <p>We are playing somewhere else that night. The nearest we can do:</p>
            {nearestFree(form.date, earliest).map((date) => (
              <button key={date} type="button" onClick={() => pick(date)}>
                {longDate(date)}
              </button>
            ))}
          </div>
        )}
        <Field id="hall" label="Name of the hall" hint="Write “not booked yet” if you are still looking." error={errors.hall}>
          {(props) => <input type="text" value={form.hall} onChange={set('hall')} {...props} />}
        </Field>
        <Field id="distance" label="How far is it?" error={errors.distance}>
          {(props) => (
            <select value={form.distance} onChange={set('distance')} {...props}>
              <option value="">Choose</option>
              {Object.entries(DISTANCES).map(([key, { label }]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field id="name" label="Your name" error={errors.name}>
          {(props) => <input type="text" autoComplete="name" value={form.name} onChange={set('name')} {...props} />}
        </Field>
        <Field id="email" label="Email" error={errors.email}>
          {(props) => <input type="email" autoComplete="email" value={form.email} onChange={set('email')} {...props} />}
        </Field>
        <Field id="notes" label="Anything we should know (optional)" hint="Steps to the stage, a low ceiling, a grandmother who leads.">
          {(props) => <textarea rows="4" value={form.notes} onChange={set('notes')} {...props} />}
        </Field>
        <button type="submit" className="button">
          Ask for this date
        </button>
      </form>

      <aside className="ticket" aria-label="Your evening and its price">
        <h2>Your evening</h2>
        <p>
          {plan.guests} guests, {plan.minutes} minutes, a floor of {plan.width} by {plan.length} metres.
        </p>
        {plan.ids?.length > 0 && (
          <ol>
            {plan.ids.map((id) => (
              <li key={id}>{findDance(id).name}</li>
            ))}
          </ol>
        )}
        <p>
          <Link to={`/evening?${writePlan(plan)}`}>Change the plan</Link>
        </p>
        {price ? (
          <table>
            <caption className="visually-hidden">Price</caption>
            <tbody>
              {price.lines.map((line) => (
                <tr key={line.label}>
                  <th scope="row">{line.label}</th>
                  <td>{pounds(line.price)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">Total</th>
                <td>{pounds(price.total)}</td>
              </tr>
            </tfoot>
          </table>
        ) : (
          <p className="ticket__wait">Choose a free date and a distance to see the price.</p>
        )}
      </aside>
    </div>
  )
}
