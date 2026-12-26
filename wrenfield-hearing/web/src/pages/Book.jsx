import { useEffect, useRef, useState } from 'react'
import SlotPicker from '../components/SlotPicker.jsx'
import { api, codes } from '../lib/api.js'
import { addDays, clock, londonNow, longDate, serviceOf, SERVICES, STAFF, staffOf } from '../lib/diary.js'
import { navigate, setSearchParam, useSearchParam } from '../router.jsx'

const FIELDS = [
  ['name', 'Your name', { autoComplete: 'name' }],
  ['email', 'Email', { type: 'email', autoComplete: 'email' }],
  ['phone', 'Mobile, for a reminder by text', { type: 'tel', autoComplete: 'tel' }],
]

/** The same rules as the API, so mistakes show before anything is sent. */
export function checkDetails({ name, email, phone }) {
  const problems = {}
  if (!name.trim()) problems.name = 'Enter your name'
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) problems.email = 'Enter an email address like name@example.com'
  if (!/^\d{10,13}$/.test(phone.replace(/[\s()+-]/g, ''))) problems.phone = 'Enter a phone number with 10 to 13 digits'
  return problems
}

function TimeLeft({ until, onEnd }) {
  const [left, setLeft] = useState(() => Math.max(0, Date.parse(until) - Date.now()))
  useEffect(() => {
    const timer = setInterval(() => setLeft(Math.max(0, Date.parse(until) - Date.now())), 1000)
    return () => clearInterval(timer)
  }, [until])
  useEffect(() => {
    if (left === 0) onEnd()
  }, [left, onEnd])
  const seconds = Math.ceil(left / 1000)
  return <span className="time-left">{Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</span>
}

export default function Book() {
  const asked = serviceOf(useSearchParam('service'))
  const service = asked?.on_its_own ? asked : null
  const skilled = STAFF.filter((s) => service && s.skills.includes(service.skill))
  const wanted = Number(useSearchParam('with'))
  const staffId = skilled.some((s) => s.id === wanted) ? wanted : null
  const [slot, setSlot] = useState(null)
  const [second, setSecond] = useState(null)
  const [held, setHeld] = useState(null)
  const [details, setDetails] = useState({ name: '', email: '', phone: '' })
  const [problems, setProblems] = useState({})
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const summary = useRef(null)
  const detailsHead = useRef(null)
  const ready = slot && (!service?.follow_up || second)

  const restart = (message) => {
    setHeld(null)
    setSlot(null)
    setSecond(null)
    setError(message)
    setRefresh((n) => n + 1)
  }
  const chooseService = (code) => {
    setSearchParam('service', code)
    setSlot(null)
    setSecond(null)
    setError(null)
  }
  useEffect(() => {
    if (held) detailsHead.current?.focus()
  }, [held])
  useEffect(() => {
    if (Object.keys(problems).length > 0) summary.current?.focus()
  }, [problems])

  const hold = async () => {
    setBusy(true)
    setError(null)
    try {
      const body = { service: service.code, ...slot, staff_id: staffId, ...(second && { follow_up: second }) }
      const visit = await api.hold(body, crypto.randomUUID())
      codes.set(visit.ref, visit.code)
      setHeld(visit)
    } catch (e) {
      restart(e.message)
    }
    setBusy(false)
  }
  const release = async () => {
    await api.cancel(held.ref, held.code).catch(() => {}) // if this fails the hold runs out by itself
    restart(null)
  }
  const submit = async (event) => {
    event.preventDefault()
    const found = checkDetails(details)
    setProblems(found)
    if (Object.keys(found).length > 0) return
    setBusy(true)
    setError(null)
    try {
      const visit = await api.confirm(held.ref, held.code, details)
      navigate(`/visits/${visit.ref}`)
    } catch (e) {
      if (e.code === 'hold_expired') restart(e.message)
      else if (e.details.length > 0) setProblems(Object.fromEntries(e.details.map((d) => [d.field, d.message])))
      else setError(e.message)
      setBusy(false)
    }
  }

  return (
    <div className="book">
      <header className="page-head">
        <h1>Book a visit</h1>
        <p>Nothing to pay now. You can move or cancel online up to the last minute, and we won’t ask why.</p>
      </header>
      {error && <p className="problem" role="alert">{error}</p>}

      {!held && (
        <>
          <fieldset className="choices">
            <legend>What do you need?</legend>
            {SERVICES.filter((s) => s.on_its_own).map((s) => (
              <label key={s.code}>
                <input type="radio" name="service" checked={service?.code === s.code} onChange={() => chooseService(s.code)} />
                <span><strong>{s.name}</strong> {s.quarters * 15} minutes, {s.price_pounds ? `£${s.price_pounds}` : 'included with your aids'}</span>
              </label>
            ))}
          </fieldset>
          {service && (
            <>
              <label className="field field--short">Who with?
                <select value={staffId ?? ''} onChange={(e) => { setSearchParam('with', e.target.value); setSlot(null); setSecond(null) }}>
                  <option value="">Anyone who is free</option>
                  {skilled.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </label>
              <SlotPicker key={`${service.code}-${staffId}`} service={service.code} staffId={staffId} value={slot} refresh={refresh}
                onChange={(next) => { setSlot(next); setSecond(null) }} label={service.follow_up ? 'When is the fitting?' : 'When?'} />
              {service.follow_up && slot && (
                <SlotPicker key={slot.day} service={service.follow_up} staffId={staffId} value={second} onChange={setSecond} refresh={refresh}
                  earliest={addDays(slot.day, service.follow_up_days[0])} latest={addDays(slot.day, service.follow_up_days[1])}
                  label="And the follow-up, two to four weeks later?" />
              )}
              <div className="book__next">
                <p aria-live="polite">
                  {slot ? <>{service.name}, <strong>{longDate(slot.day)} at {clock(slot.start)}</strong>{second && <>, then a follow-up on <strong>{longDate(second.day)} at {clock(second.start)}</strong></>}</> : 'Choose a time to carry on.'}
                </p>
                <button type="button" className="button" disabled={!ready || busy} onClick={hold}>{busy ? 'Keeping your time' : 'Keep this time'}</button>
              </div>
            </>
          )}
        </>
      )}

      {held && (
        <form noValidate onSubmit={submit} className="details">
          <h2 ref={detailsHead} tabIndex={-1}>
            {serviceOf(held.service).name}, {longDate(held.day)} at {clock(held.start)}
          </h2>
          <p>
            With {staffOf(held.staff_id).name}.
            {held.follow_up && <> Follow-up on {longDate(held.follow_up.day)} at {clock(held.follow_up.start)}.</>}
            {' '}We are keeping this for you for <TimeLeft until={held.hold_expires_at} onEnd={() => restart('We kept that time for ten minutes. Please choose again.')} />.
          </p>
          {Object.keys(problems).length > 0 && (
            <div className="problem" role="alert" tabIndex={-1} ref={summary}>
              <p>Please fix {Object.keys(problems).length === 1 ? 'one thing' : `${Object.keys(problems).length} things`}:</p>
              <ul>{Object.entries(problems).map(([field, text]) => <li key={field}><a href={`#${field}`} onClick={(e) => { e.preventDefault(); document.getElementById(field)?.focus() }}>{text}</a></li>)}</ul>
            </div>
          )}
          {FIELDS.map(([field, label, extra]) => (
            <div className="field" key={field}>
              <label htmlFor={field}>{label}</label>
              <input id={field} name={field} value={details[field]} aria-invalid={Boolean(problems[field])}
                aria-describedby={problems[field] ? `${field}-problem` : undefined}
                onChange={(e) => setDetails({ ...details, [field]: e.target.value })} {...extra} />
              {problems[field] && <p id={`${field}-problem`} className="field__problem">{problems[field]}</p>}
            </div>
          ))}
          <p className="actions">
            <button type="submit" className="button" disabled={busy}>{busy ? 'Booking' : 'Book this visit'}</button>
            <button type="button" className="quiet" onClick={release} disabled={busy}>Choose another time</button>
          </p>
          <p className="note">We use these to reach you about this visit. If you cancel, they are deleted at once. Today is {longDate(londonNow().day)}.</p>
        </form>
      )}
    </div>
  )
}
