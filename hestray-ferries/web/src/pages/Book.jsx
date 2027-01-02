import { useEffect, useRef, useState } from 'react'
import { DeckPlan } from '../components/DeckPlan.jsx'
import { LegTabs } from '../components/LegTabs.jsx'
import { VehicleFields } from '../components/VehicleFields.jsx'
import { Verdict } from '../components/Verdict.jsx'
import { api, idempotencyKey } from '../lib/api.js'
import { clock, day, plural, pounds } from '../lib/format.js'
import { Link, useRouter } from '../lib/router.jsx'
import { portName, useShip } from '../lib/ship.js'
import { readTrip, tripBody, tripErrors, writeTrip } from '../lib/trip.js'
import { useFit } from '../lib/useFit.js'

function contactErrors({ name, email }) {
  const errors = {}
  if (name.trim().length < 2) errors.name = 'Tell us who the booking is for'
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) errors.email = 'An email address looks like sam@example.org'
  return errors
}

function Ticket({ ticket, fit, trip, ship }) {
  const heading = useRef(null)
  useEffect(() => heading.current?.focus(), [])
  const waiting = ticket.status === 'standby'
  return (
    <section className={`ticket${waiting ? ' ticket--waiting' : ''}`} role="status">
      <h2 ref={heading} tabIndex={-1}>{waiting ? 'You are on standby' : 'You have a place'}</h2>
      <p>
        {waiting
          ? 'If somebody cancels and your vehicle fits, the place is yours without doing anything. Look up your booking to see where you are in the queue.'
          : `Be at ${portName(ship, trip.origin)} pier by ${clock(fit.leaves)}, less fifteen minutes, on ${day(fit.leaves)}.${trip.type === 'foot' ? '' : ' Your lane may change before loading. Your place won’t.'}`}
      </p>
      <dl>
        <div><dt>Reference</dt><dd>{ticket.reference}</dd></div>
        <div><dt>Code</dt><dd>{ticket.code}</dd></div>
        <div><dt>{waiting ? 'To pay if you get on' : 'To pay at the pier'}</dt><dd>{pounds(ticket.fare_pence)}</dd></div>
      </dl>
      <p className="small">Write both down. We show the code once and can’t look it up for you.</p>
      <Link to="/booking">See or cancel a booking</Link>
    </section>
  )
}

function Form({ ship, sailing }) {
  const { search, navigate } = useRouter()
  const [trip, setTrip] = useState(() => readTrip(search, ship))
  const [leg, setLeg] = useState(null)
  const [contact, setContact] = useState({ name: '', email: '' })
  const [errors, setErrors] = useState({})
  const [problem, setProblem] = useState(null)
  const [ticket, setTicket] = useState(null)
  const [sending, setSending] = useState(false)
  const key = useRef(null)
  const form = useRef(null)
  const measures = tripErrors(trip, ship)
  const wrong = Object.keys(measures).length > 0
  const { fit, error, asking } = useFit(sailing, wrong ? null : tripBody(trip))
  const shown = leg ?? fit?.board ?? 0

  const change = (next) => {
    setTrip(next)
    setProblem(null)
    key.current = null
    navigate(`/book?${writeTrip(next, { sailing })}`, { replace: true })
  }

  const submit = async (event) => {
    event.preventDefault()
    const found = contactErrors(contact)
    setErrors(found)
    if (wrong || Object.keys(found).length) {
      requestAnimationFrame(() => form.current?.querySelector('[aria-invalid="true"]')?.focus())
      return
    }
    setSending(true)
    setProblem(null)
    key.current ??= idempotencyKey()
    try {
      const made = await api('/bookings', {
        method: 'POST',
        headers: { 'Idempotency-Key': key.current },
        body: { ...tripBody(trip), sailing, ...contact, standby: !fit.fits },
      })
      setTicket(made)
    } catch (failure) {
      setProblem(failure.message)
      if (failure.status) key.current = null // a refusal is final; a lost connection is not
    } finally {
      setSending(false)
    }
  }

  if (error) {
    return (
      <>
        <p className="notice" role="alert">{error.message}</p>
        <Link className="button" to="/sailings">See the sailings</Link>
      </>
    )
  }
  if (ticket) return <><DeckPlan spots={fit.deck[shown]} route={fit.route} /><Ticket ticket={ticket} fit={fit} trip={trip} ship={ship} /></>

  return (
    <>
      <p className="lead">
        {fit
          ? `${day(fit.leaves)}. Leaves ${portName(ship, trip.origin)} at ${clock(fit.leaves)}, arrives ${portName(ship, trip.destination)} at ${clock(fit.arrives)}.`
          : 'Finding your sailing…'}
      </p>
      <div className="book__deck">
        {fit && <LegTabs route={fit.route} leg={shown} onChange={setLeg} />}
        <DeckPlan spots={fit?.deck[shown]} route={fit?.route ?? ['KIL', 'HES', 'HSK']} busy={asking} />
      </div>
      <form ref={form} className="book" onSubmit={submit} noValidate>
        <div className="book__trip">
          <VehicleFields trip={trip} errors={measures} onChange={change} foot />
          <div className="field field--people">
            <label htmlFor="people">People, driver included</label>
            <select id="people" value={trip.people} onChange={(e) => change({ ...trip, people: Number(e.target.value) })}>
              {[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </div>
        </div>
        <div className="book__you">
          {!wrong && <Verdict fit={fit} trip={trip} asking={asking} />}
          {fit && !fit.open && <p className="notice">Booking for this sailing has closed.</p>}
          {['name', 'email'].map((field) => (
            <div className="field" key={field}>
              <label htmlFor={field}>{field === 'name' ? 'Your name' : 'Email'}</label>
              <input id={field} type={field === 'email' ? 'email' : 'text'} autoComplete={field} value={contact[field]} aria-invalid={Boolean(errors[field])} aria-describedby={errors[field] ? `${field}-error` : undefined} onChange={(e) => setContact({ ...contact, [field]: e.target.value })} />
              {errors[field] && <p className="field__error" id={`${field}-error`}>{errors[field]}</p>}
            </div>
          ))}
          {problem && <p className="notice" role="alert">{problem}</p>}
          {fit && <p className="fare"><strong>{pounds(fit.fare_pence)}</strong> for {plural(trip.people, 'person', 'people')}{trip.type !== 'foot' && ' and the vehicle'}</p>}
          <button className="button" type="submit" disabled={!fit?.open || wrong || asking || sending}>
            {sending ? 'Booking…' : fit && !fit.fits ? 'Join standby' : 'Book this place'}
          </button>
          <p className="small">A demonstration. Nothing is charged and no email is sent.</p>
        </div>
      </form>
    </>
  )
}

export function Book() {
  const { search } = useRouter()
  const { data: ship, error } = useShip()
  const sailing = new URLSearchParams(search).get('sailing')
  return (
    <div className="page wrap">
      <h1 tabIndex={-1}>Book a place</h1>
      {error && <p className="notice" role="alert">{error.message}</p>}
      {!sailing && (
        <>
          <p className="lead">Choose a sailing first.</p>
          <Link className="button" to="/sailings">See the sailings</Link>
        </>
      )}
      {ship && sailing && <Form key={sailing} ship={ship} sailing={sailing} />}
    </div>
  )
}
