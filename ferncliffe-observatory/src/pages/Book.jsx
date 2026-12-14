import { useEffect, useRef, useState } from 'react'
import { bookedFor, loadBookings, saveBooking } from '../lib/bookings.js'
import { useNow } from '../lib/now.js'
import { replaceQuery } from '../lib/router.js'
import { isPublicEvening, sessionOn, spacesLeft } from '../lib/sessions.js'
import { TICKET_LABELS, bestPrice, bookingRef, checkDetails, checkParty, gbp, people } from '../lib/tickets.js'
import { formatDate, formatTime, isoDate } from '../lib/time.js'
import NotFound from './NotFound.jsx'

const count = (v) => Math.min(8, Math.max(0, Number.parseInt(v, 10) || 0))

function ErrorSummary({ errors }) {
  const ref = useRef(null)
  useEffect(() => { ref.current?.focus() }, [errors])
  if (errors.length === 0) return null
  return (
    <div className="error-summary" role="alert" tabIndex={-1} ref={ref} aria-labelledby="error-title">
      <h2 id="error-title">There is a problem</h2>
      <ul>
        {errors.map((e) => <li key={e.field + e.message}><a href={`#${e.field}`} onClick={(ev) => { ev.preventDefault(); document.getElementById(e.field)?.focus() }}>{e.message}</a></li>)}
      </ul>
    </div>
  )
}

const fieldError = (errors, field) => errors.find((e) => e.field === field)?.message

export default function Book({ params, query }) {
  const now = useNow()
  const session = sessionOn(params.date)
  const [tickets, setTickets] = useState({ adult: count(query.a ?? 2), concession: count(query.s), child: count(query.c) })
  const [details, setDetails] = useState({ name: '', email: '', phone: '', needs: '', agree: false })
  const [step, setStep] = useState('tickets')
  const [errors, setErrors] = useState([])
  const [done, setDone] = useState(null)

  useEffect(() => {
    if (session) replaceQuery(`/book/${params.date}`, { a: tickets.adult, s: tickets.concession || undefined, c: tickets.child || undefined })
  }, [tickets, params.date, session])

  if (!session || !isPublicEvening(session.date) || session.date < isoDate(now)) return <NotFound what="evening" />

  const left = spacesLeft(session, bookedFor(session.id, loadBookings()))
  const price = bestPrice(tickets)
  const party = people(tickets)

  if (done) {
    return (
      <div className="page book">
        <div className="confirmation" role="status">
          <p className="eyebrow">Booking confirmed (demo)</p>
          <h1>See you on the moor, {done.name.split(' ')[0]}</h1>
          <p className="confirmation__ref">Reference <strong>{done.ref}</strong></p>
          <p>{done.people} {done.people === 1 ? 'place' : 'places'} for {formatDate(session.start)}, doors at {formatTime(session.start)}. Total {gbp(done.total)}, paid on the door (demo: no payment is taken).</p>
          <p>{session.title}: {session.blurb}</p>
          <p><a className="button" href="#/visit">Back to all dates</a> <a className="button" href={`#/sky?date=${session.date}&t=${session.startAfterNoon + 60}`}>See that night’s sky</a></p>
        </div>
      </div>
    )
  }

  const setN = (k) => (e) => setTickets({ ...tickets, [k]: count(e.target.value) })
  const setD = (k) => (e) => setDetails({ ...details, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const next = (e) => {
    e.preventDefault()
    if (step === 'tickets') {
      const errs = checkParty(tickets, left)
      setErrors(errs)
      if (errs.length === 0) setStep('details')
    } else if (step === 'details') {
      const errs = checkDetails(details)
      setErrors(errs)
      if (errs.length === 0) setStep('review')
    } else {
      const ref = bookingRef(`${session.id}|${details.email}|${party}|${Date.now()}`)
      saveBooking({ ref, session: session.id, people: party, total: price.total, name: details.name.trim() })
      setDone({ ref, people: party, total: price.total, name: details.name.trim() })
      window.scrollTo?.(0, 0)
    }
  }

  const steps = [['tickets', 'Tickets'], ['details', 'Your details'], ['review', 'Check and book']]
  const index = steps.findIndex(([k]) => k === step)

  return (
    <div className="page book">
      <a href="#/visit" className="back-link">All evenings</a>
      <p className="eyebrow">{session.title}</p>
      <h1>Book {formatDate(session.start)}</h1>
      <p className="lede">Doors {formatTime(session.start)}, ends {formatTime(session.end)}. {left} of {session.capacity} places left.</p>

      <ol className="stepper" aria-label="Booking steps">
        {steps.map(([key, label], i) => (
          <li key={key} className={i < index ? 'stepper__done' : i === index ? 'stepper__now' : ''} aria-current={i === index ? 'step' : undefined}>{label}</li>
        ))}
      </ol>

      <ErrorSummary errors={errors} />

      <form className="book__form" onSubmit={next} noValidate>
        {step === 'tickets' && (
          <fieldset>
            <legend><h2>How many tickets?</h2></legend>
            {['adult', 'concession', 'child'].map((k) => (
              <div className={`field field--count ${fieldError(errors, k) ? 'field--error' : ''}`} key={k}>
                <label htmlFor={k}>{TICKET_LABELS[k]}</label>
                {fieldError(errors, k) && <p className="field__error" id={`${k}-error`}>{fieldError(errors, k)}</p>}
                <input id={k} type="number" inputMode="numeric" min="0" max="8" value={tickets[k]} onChange={setN(k)} aria-describedby={fieldError(errors, k) ? `${k}-error` : undefined} />
              </div>
            ))}
          </fieldset>
        )}

        {step === 'details' && (
          <fieldset>
            <legend><h2>Lead booker</h2></legend>
            {[['name', 'Full name', 'text', 'name'], ['email', 'Email', 'email', 'email'], ['phone', 'Mobile (optional, for cancellations if the road is snowed in)', 'tel', 'tel']].map(([k, label, type, auto]) => (
              <div className={`field ${fieldError(errors, k) ? 'field--error' : ''}`} key={k}>
                <label htmlFor={k}>{label}</label>
                {fieldError(errors, k) && <p className="field__error" id={`${k}-error`}>{fieldError(errors, k)}</p>}
                <input id={k} type={type} autoComplete={auto} value={details[k]} onChange={setD(k)} aria-describedby={fieldError(errors, k) ? `${k}-error` : undefined} />
              </div>
            ))}
            <div className="field">
              <label htmlFor="needs">Access needs (optional)</label>
              <p className="field__hint" id="needs-hint">For example: wheelchair user, so the step-free 8-inch please.</p>
              <textarea id="needs" rows="3" value={details.needs} onChange={setD('needs')} aria-describedby="needs-hint" />
            </div>
            <div className={`field field--check ${fieldError(errors, 'agree') ? 'field--error' : ''}`}>
              {fieldError(errors, 'agree') && <p className="field__error" id="agree-error">{fieldError(errors, 'agree')}</p>}
              <label><input id="agree" type="checkbox" checked={details.agree} onChange={setD('agree')} /> I have read the visiting advice (warm clothes, no white torches)</label>
            </div>
          </fieldset>
        )}

        {step === 'review' && (
          <section aria-labelledby="review-title">
            <h2 id="review-title">Check your booking</h2>
            <dl className="review">
              <div><dt>Evening</dt><dd>{formatDate(session.start)}, {formatTime(session.start)}</dd></div>
              <div><dt>Lead booker</dt><dd>{details.name}, {details.email}</dd></div>
              <div><dt>Party</dt><dd>{party} {party === 1 ? 'person' : 'people'}</dd></div>
            </dl>
          </section>
        )}

        <section className="basket" aria-labelledby="basket-title">
          <h2 id="basket-title" className="visually-hidden">Price</h2>
          {price.lines.length === 0 ? <p className="empty">No tickets chosen yet.</p> : (
            <table className="basket__table">
              <tbody>
                {price.lines.map((l) => <tr key={l.label}><th scope="row">{l.n} × {l.label}</th><td>{gbp(l.subtotal)}</td></tr>)}
              </tbody>
              <tfoot><tr><th scope="row">Total</th><td>{gbp(price.total)}</td></tr></tfoot>
            </table>
          )}
          {price.saving > 0 && <p className="basket__saving">Family ticket applied: you save {gbp(price.saving)}.</p>}
        </section>

        <div className="book__actions">
          {index > 0 && <button type="button" className="button" onClick={() => { setErrors([]); setStep(steps[index - 1][0]) }}>Back</button>}
          <button type="submit" className="button button--primary">{step === 'review' ? 'Confirm booking (demo)' : 'Continue'}</button>
        </div>
      </form>
    </div>
  )
}
