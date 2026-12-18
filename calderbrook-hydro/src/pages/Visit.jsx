import { useMemo, useRef, useState } from 'react'
import { ErrorSummary, Field } from '../components/Field.jsx'
import { replaceQuery, setQuery } from '../lib/router.js'
import { MAX_GROUP, monthsOf, placesLeft, reference, slotLabel, tourSlots, validateBooking } from '../lib/tours.js'

const KEY = 'calderbrook-bookings'
const LABELS = { slot: 'slot-list', size: 'b-size', name: 'b-name', email: 'b-email' }

function loadBooked() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? '{}')
  } catch {
    return {}
  }
}

function monthName(key) {
  const [y, m] = key.split('-').map(Number)
  return new Intl.DateTimeFormat('en-GB', { month: 'long', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, 1)))
}

export default function Visit({ query }) {
  const slots = useMemo(() => tourSlots(), [])
  const months = monthsOf(slots)
  const month = months.includes(query.month) ? query.month : months[0]
  const [booked, setBooked] = useState(loadBooked)
  const [slotId, setSlotId] = useState(slots.some((s) => s.id === query.slot) ? query.slot : '')
  const [form, setForm] = useState({ size: '2', name: '', email: '' })
  const [errors, setErrors] = useState({})
  const [done, setDone] = useState(null)
  const summary = useRef(null)
  const slot = slots.find((s) => s.id === slotId)
  const visible = slots.filter((s) => s.date.startsWith(month))

  const pickMonth = (m) => {
    setQuery('/visit', { month: m, slot: slotId || undefined })
  }
  const pickSlot = (id) => {
    setSlotId(id)
    replaceQuery('/visit', { month, slot: id })
  }

  const submit = (e) => {
    e.preventDefault()
    const found = validateBooking(form, slot, booked[slotId] ?? 0)
    setErrors(found)
    if (Object.keys(found).length) {
      requestAnimationFrame(() => summary.current?.focus())
      return
    }
    const size = Number(form.size)
    const next = { ...booked, [slotId]: (booked[slotId] ?? 0) + size }
    try {
      sessionStorage.setItem(KEY, JSON.stringify(next))
    } catch {
      // storage refused: the booking still shows for this visit
    }
    setBooked(next)
    setDone({ ref: reference(slotId, form.name, size), label: slotLabel(slot), size, name: form.name.trim() })
  }

  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Visit the weir</p>
        <h1>Walk down to the screw house</h1>
        <p className="lead">
          A volunteer takes you from the old mill yard along the river to the weir, into the screw house and up
          to the fish pass. About 90 minutes, free, and no special boots needed. Walks run every Saturday from
          March to October 2027.
        </p>
      </header>

      <section className="visit-info" aria-label="Before you come">
        <div>
          <h2 className="section-title">Getting there</h2>
          <p>Meet at the gate of Hebble Mill Yard, Mill Bank, Hebbleford. The Calder Valley bus stops at Mill Bank every 20 minutes. There is no car park at the weir.</p>
        </div>
        <div>
          <h2 className="section-title">Access</h2>
          <p>The path to the screw house is level and step-free, with a viewing platform beside the screw. The fish pass is reached by 24 stone steps; your guide can describe it from the top instead.</p>
        </div>
      </section>

      {done ? (
        <section className="confirm" aria-labelledby="done-title">
          <h2 id="done-title" tabIndex={-1} ref={(el) => el?.focus()}>You’re booked, {done.name}</h2>
          <p className="confirm__ref">Reference <strong>{done.ref}</strong></p>
          <p>{done.size} {done.size === 1 ? 'place' : 'places'} on {done.label}. Bring the reference on your phone or written down.</p>
          <p className="confirm__note">This is a demonstration site: no email has been sent and nothing has left your browser.</p>
          <button type="button" className="button" onClick={() => { setDone(null); setSlotId(''); setForm({ size: '2', name: '', email: '' }) }}>Book another walk</button>
        </section>
      ) : (
        <section className="booking" aria-labelledby="book-title">
          <h2 id="book-title" className="section-title">Book a walk</h2>
          <form noValidate onSubmit={submit}>
            <ErrorSummary errors={errors} labels={LABELS} summaryRef={summary} />
            <div className="months" role="group" aria-label="Month">
              {months.map((m) => (
                <button key={m} type="button" className="month" aria-pressed={m === month} onClick={() => pickMonth(m)}>{monthName(m)}</button>
              ))}
            </div>
            <fieldset className={`slots ${errors.slot ? 'field--error' : ''}`} id="slot-list" tabIndex={-1}>
              <legend>Walks in {monthName(month)} 2027</legend>
              {errors.slot && <p className="field__error">{errors.slot}</p>}
              <div className="slots__grid">
                {visible.map((s) => {
                  const left = placesLeft(s, booked[s.id] ?? 0)
                  return (
                    <label key={s.id} className={`slot ${left === 0 ? 'slot--full' : ''} ${s.id === slotId ? 'slot--on' : ''}`}>
                      <input type="radio" name="slot" value={s.id} checked={s.id === slotId} disabled={left === 0} onChange={() => pickSlot(s.id)} />
                      <span className="slot__when">{slotLabel(s)}</span>
                      <span className="slot__left">{left === 0 ? 'Full' : `${left} ${left === 1 ? 'place' : 'places'} left`}</span>
                    </label>
                  )
                })}
              </div>
            </fieldset>
            <div className="form-grid">
              <Field id="b-size" label="How many of you?" hint={`Up to ${MAX_GROUP}. Under-16s come with an adult.`} error={errors.size}>
                {(p) => (
                  <select {...p} value={form.size} onChange={(e) => setForm((f) => ({ ...f, size: e.target.value }))}>
                    {Array.from({ length: MAX_GROUP }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1}</option>)}
                  </select>
                )}
              </Field>
              <Field id="b-name" label="Lead name" error={errors.name}>
                {(p) => <input {...p} autoComplete="name" value={form.name} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />}
              </Field>
              <Field id="b-email" label="Email for the reminder" error={errors.email}>
                {(p) => <input {...p} type="email" autoComplete="email" value={form.email} onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))} />}
              </Field>
            </div>
            <button type="submit" className="button button--primary">Book {slot ? slotLabel(slot) : 'this walk'}</button>
          </form>
        </section>
      )}
    </>
  )
}
