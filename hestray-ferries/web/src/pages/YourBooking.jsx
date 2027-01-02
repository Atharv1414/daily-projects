import { useState } from 'react'
import { api } from '../lib/api.js'
import { clock, day, metres, plural, pounds } from '../lib/format.js'
import { portName, useShip, vehicleName } from '../lib/ship.js'

const STATUS = { confirmed: 'Confirmed', standby: 'On standby', cancelled: 'Cancelled' }

function Details({ booking, ship, onCancel, working }) {
  const [sure, setSure] = useState(false)
  const first = booking.standby_ahead === 0
  return (
    <section className="ticket" aria-labelledby="found">
      <h2 id="found">{STATUS[booking.status]}</h2>
      {booking.status === 'standby' && (
        <p>{first ? 'You are first in the queue.' : `${plural(booking.standby_ahead, 'booking')} ahead of you.`} A place is yours as soon as one comes up that fits.</p>
      )}
      <dl>
        <div><dt>Sailing</dt><dd>{day(booking.leaves)}</dd></div>
        <div><dt>{portName(ship, booking.origin)}</dt><dd>{clock(booking.leaves)}</dd></div>
        <div><dt>{portName(ship, booking.destination)}</dt><dd>{clock(booking.arrives)}</dd></div>
        <div><dt>People</dt><dd>{booking.passengers}</dd></div>
        <div><dt>Vehicle</dt><dd>{booking.vehicle ? `${vehicleName(ship, booking.vehicle)}, ${metres(booking.length_cm)} long` : 'None'}</dd></div>
        <div><dt>Fare</dt><dd>{pounds(booking.fare_pence)}</dd></div>
      </dl>
      {booking.can_cancel && !sure && <button type="button" className="button button--quiet" onClick={() => setSure(true)}>Cancel this booking</button>}
      {booking.can_cancel && sure && (
        <div className="sure">
          <p>This gives your place to the next person waiting. It can’t be undone.</p>
          <button type="button" className="button" disabled={working} onClick={onCancel}>Yes, cancel it</button>
          <button type="button" className="button button--quiet" onClick={() => setSure(false)}>Keep it</button>
        </div>
      )}
    </section>
  )
}

export function YourBooking() {
  const { data: ship } = useShip()
  const [form, setForm] = useState({ reference: '', code: '' })
  const [booking, setBooking] = useState(null)
  const [problem, setProblem] = useState(null)
  const [working, setWorking] = useState(false)

  const ask = async (action) => {
    setWorking(true)
    setProblem(null)
    const path = `/bookings/${encodeURIComponent(form.reference.trim())}`
    const options = { method: 'POST', body: { code: form.code.trim() } }
    try {
      if (action === 'cancel') await api(`${path}/cancel`, options)
      setBooking(await api(`${path}/view`, options))
    } catch (failure) {
      setProblem(failure.message)
      if (action === 'view') setBooking(null)
    } finally {
      setWorking(false)
    }
  }

  const submit = (event) => {
    event.preventDefault()
    if (!form.reference.trim() || !form.code.trim()) setProblem('We need both the reference and the code.')
    else ask('view')
  }

  return (
    <div className="page wrap">
      <h1 tabIndex={-1}>Your booking</h1>
      <p className="lead">See your crossing, check your place in the standby queue, or give your place to somebody else.</p>
      <form className="lookup" onSubmit={submit} noValidate>
        {[['reference', 'Reference'], ['code', 'Code']].map(([name, label]) => (
          <div className="field" key={name}>
            <label htmlFor={name}>{label}</label>
            <input id={name} value={form[name]} autoComplete="off" autoCapitalize="characters" spellCheck="false" onChange={(e) => setForm({ ...form, [name]: e.target.value })} />
          </div>
        ))}
        <button className="button" type="submit" disabled={working}>Find it</button>
      </form>
      <div role="alert">{problem && <p className="notice">{problem}</p>}</div>
      <div aria-live="polite">{booking && ship && <Details key={booking.status} booking={booking} ship={ship} working={working} onCancel={() => ask('cancel')} />}</div>
    </div>
  )
}
