import { useEffect, useMemo, useRef, useState } from 'react'
import CityMap from '../components/CityMap.jsx'
import ElevationProfile from '../components/ElevationProfile.jsx'
import PriceTicket from '../components/PriceTicket.jsx'
import { api, idempotencyKey } from '../lib/api.js'
import { dayLabel, km } from '../lib/format.js'
import { avoidedStreets, PLACE_BY_ID, PLACES } from '../lib/kelderby.js'
import { parcelError, quote, SIZES, SPEEDS } from '../lib/pricing.js'
import { readQuote, writeQuote } from '../lib/quoteUrl.js'
import { useRouter } from '../lib/router.jsx'

const pad = (n) => String(n).padStart(2, '0')
const isoDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

/** The next six days the co-op is open (Monday to Saturday). */
export function openDays(from = new Date(), count = 6) {
  const days = []
  const d = new Date(from.getFullYear(), from.getMonth(), from.getDate())
  while (days.length < count) {
    if (d.getDay() !== 0) days.push(isoDay(d))
    d.setDate(d.getDate() + 1)
  }
  return days
}

function useSlots(day, size, enabled) {
  const [state, setState] = useState({ status: 'idle', slots: [], error: null })
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    if (!enabled) return undefined
    let live = true
    setState((s) => ({ ...s, status: 'loading', error: null }))
    api(`/slots?date=${day}&size=${size}`)
      .then((data) => live && setState({ status: 'ready', slots: data.slots, error: null }))
      .catch((error) => live && setState({ status: 'error', slots: [], error: error.message }))
    return () => {
      live = false
    }
  }, [day, size, enabled, attempt])
  return [state, () => setAttempt((n) => n + 1)]
}

export default function Send() {
  const { search, navigate } = useRouter()
  const q = useMemo(() => readQuote(search), [search])
  const [kgText, setKgText] = useState(String(q.kg))
  const [nextPick, setNextPick] = useState('pickup')
  const days = useMemo(() => openDays(), [])
  const [day, setDay] = useState(days[0])
  const [slotId, setSlotId] = useState(null)
  const [sender, setSender] = useState('')
  const [recipient, setRecipient] = useState('')
  const [notes, setNotes] = useState('')
  const [errors, setErrors] = useState([])
  const [submitError, setSubmitError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const summaryRef = useRef(null)
  const keyRef = useRef({ payload: null, key: null })

  const kg = Number(kgText)
  const weightError = kgText.trim() === '' ? 'Enter the weight in kilograms.' : parcelError(q.size, kg, q.speed)
  const result = weightError ? null : quote({ ...q, kg })
  const scheduled = q.speed === 'scheduled'
  const [slotState, retrySlots] = useSlots(day, q.size, scheduled)

  const update = (patch) => {
    const next = { ...q, ...patch }
    if (next.pickup === next.dropoff) return
    if (patch.size && !weightError && kg > SIZES[patch.size].max_kg) {
      next.kg = SIZES[patch.size].max_kg
      setKgText(String(next.kg))
    }
    navigate(`/send${writeQuote(next)}`, { replace: true })
    if (patch.size || patch.speed) setSlotId(null)
  }

  const onPick = (id) => {
    if (nextPick === 'pickup') {
      if (id !== q.dropoff) update({ pickup: id })
      setNextPick('dropoff')
    } else {
      if (id !== q.pickup) update({ dropoff: id })
      setNextPick('pickup')
    }
  }

  const onWeight = (text) => {
    setKgText(text)
    const value = Number(text)
    if (Number.isInteger(value) && !parcelError(q.size, value, q.speed)) {
      navigate(`/send${writeQuote({ ...q, kg: value })}`, { replace: true })
    }
  }

  const validate = () => {
    const found = []
    if (weightError) found.push(['kg', weightError])
    if (scheduled && !slotId) found.push([`slot-${day}`, 'Choose a collection slot.'])
    if (sender.trim().length < 2) found.push(['sender', 'Enter who is sending it (at least 2 characters).'])
    if (recipient.trim().length < 2) found.push(['recipient', 'Enter who will receive it (at least 2 characters).'])
    return found
  }

  const onSubmit = async (event) => {
    event.preventDefault()
    setSubmitError(null)
    const found = validate()
    setErrors(found)
    if (found.length) {
      requestAnimationFrame(() => summaryRef.current?.focus())
      return
    }
    const payload = {
      pickup: q.pickup,
      dropoff: q.dropoff,
      size: q.size,
      kg,
      speed: q.speed,
      slot_id: scheduled ? slotId : null,
      sender_name: sender.trim(),
      recipient_name: recipient.trim(),
      notes: notes.trim(),
    }
    const fingerprint = JSON.stringify(payload)
    if (keyRef.current.payload !== fingerprint) keyRef.current = { payload: fingerprint, key: idempotencyKey() }
    setSubmitting(true)
    try {
      const job = await api('/jobs', { method: 'POST', body: payload, headers: { 'Idempotency-Key': keyRef.current.key } })
      navigate(`/track/${job.code}?new=1`)
    } catch (error) {
      setSubmitError(error.message)
      if (error.code === 'slot_unavailable') retrySlots()
    } finally {
      setSubmitting(false)
    }
  }

  const errorFor = (id) => errors.find(([field]) => field === id)?.[1]
  const avoided = result ? avoidedStreets(result.route, result.shortest) : []

  return (
    <div className="send">
      <header className="page-head">
        <p className="eyebrow">Send a parcel</p>
        <h1 tabIndex={-1}>Where is it going?</h1>
        <p>Pick two places on the map or from the lists. The price updates as you go and the link can be shared.</p>
      </header>

      <form className="send__grid" onSubmit={onSubmit} noValidate>
        <div className="send__map">
          <p className="send__hint" aria-live="polite">
            Next map tap sets the <strong>{nextPick === 'pickup' ? 'pickup (A)' : 'drop-off (B)'}</strong>.
          </p>
          <CityMap
            route={result?.route}
            shortest={result?.shortest}
            pickup={q.pickup}
            dropoff={q.dropoff}
            onPick={onPick}
            nextPick={nextPick}
            title="Map of Kelderby. Choose a place to set the pickup or drop-off."
          />
          {result && <ElevationProfile route={result.route} shortest={result.shortest} />}
        </div>

        <div className="send__form">
          {errors.length > 0 && (
            <div className="error-summary" role="alert" tabIndex={-1} ref={summaryRef} aria-labelledby="error-summary-title">
              <h2 id="error-summary-title">Check these before booking</h2>
              <ul>
                {errors.map(([field, message]) => (
                  <li key={field}>
                    <a href={`#${field}`}>{message}</a>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <fieldset className="panel">
            <legend>Route</legend>
            <div className="field-pair">
              <label className="field">
                <span>Pickup (A)</span>
                <select id="pickup" value={q.pickup} onChange={(e) => update({ pickup: e.target.value })}>
                  {PLACES.map((p) => (
                    <option key={p.id} value={p.id} disabled={p.id === q.dropoff}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Drop-off (B)</span>
                <select id="dropoff" value={q.dropoff} onChange={(e) => update({ dropoff: e.target.value })}>
                  {PLACES.map((p) => (
                    <option key={p.id} value={p.id} disabled={p.id === q.pickup}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {result && (
              <p className="route-summary" aria-live="polite">
                {km(result.route.distance_m)} with {result.route.climb_m} m of climbing, via{' '}
                {result.route.places.slice(1, -1).map((id) => PLACE_BY_ID[id].name).join(', ') || 'the direct street'}.
                {avoided.length > 0 && (
                  <>
                    {' '}
                    We avoid {avoided.join(' and ')}: the shortest way is {km(result.shortest.distance_m)} but climbs{' '}
                    {result.shortest.climb_m} m.
                  </>
                )}
              </p>
            )}
          </fieldset>

          <fieldset className="panel">
            <legend>What you are sending</legend>
            <div className="choices" role="radiogroup" aria-label="Size">
              {Object.entries(SIZES).map(([key, s]) => (
                <label key={key} className={`choice${q.size === key ? ' is-on' : ''}`}>
                  <input type="radio" name="size" value={key} checked={q.size === key} onChange={() => update({ size: key })} />
                  <span className="choice__title">{s.label}</span>
                  <span className="choice__meta">
                    up to {s.max_kg} kg{s.bike === 'trike' ? ' · trike' : ''}
                  </span>
                </label>
              ))}
            </div>
            <label className={`field field--narrow${errorFor('kg') || weightError ? ' has-error' : ''}`}>
              <span>Weight in kg</span>
              {weightError && (
                <span className="field__error" id="kg-error">
                  {weightError}
                </span>
              )}
              <input
                id="kg"
                inputMode="numeric"
                value={kgText}
                onChange={(e) => onWeight(e.target.value)}
                aria-invalid={Boolean(weightError)}
                aria-describedby={weightError ? 'kg-error' : undefined}
              />
            </label>
          </fieldset>

          <fieldset className="panel">
            <legend>How soon</legend>
            <div className="choices choices--speed">
              {Object.entries(SPEEDS).map(([key, s]) => (
                <label key={key} className={`choice${q.speed === key ? ' is-on' : ''}`}>
                  <input type="radio" name="speed" value={key} checked={q.speed === key} onChange={() => update({ speed: key })} />
                  <span className="choice__title">{s.label}</span>
                  <span className="choice__meta">
                    {s.percent === 100 ? 'standard price' : `+${s.percent - 100}%${s.flat_pence ? ' and £3' : ''}`}
                  </span>
                </label>
              ))}
            </div>
            {scheduled ? (
              <div className="slots">
                <div className="days" role="group" aria-label="Collection day">
                  {days.map((d) => (
                    <button
                      key={d}
                      type="button"
                      className={`day${d === day ? ' is-on' : ''}`}
                      aria-pressed={d === day}
                      onClick={() => {
                        setDay(d)
                        setSlotId(null)
                      }}
                    >
                      {dayLabel(d)}
                    </button>
                  ))}
                </div>
                {slotState.status === 'loading' && <p className="muted">Checking which riders are free…</p>}
                {slotState.status === 'error' && (
                  <p className="inline-error" role="alert">
                    {slotState.error}{' '}
                    <button type="button" className="link-button" onClick={retrySlots}>
                      Try again
                    </button>
                  </p>
                )}
                {slotState.status === 'ready' && (
                  <div className={`slot-list${errorFor(`slot-${day}`) ? ' has-error' : ''}`} role="radiogroup" aria-label="Collection slot" id={`slot-${day}`}>
                    {slotState.slots.length === 0 && <p className="muted">No slots can be booked on this day.</p>}
                    {slotState.slots.map((s) => {
                      const disabled = !s.open || s.remaining === 0
                      return (
                        <label key={s.id} className={`slot${slotId === s.id ? ' is-on' : ''}${disabled ? ' is-off' : ''}`}>
                          <input type="radio" name="slot" value={s.id} disabled={disabled} checked={slotId === s.id} onChange={() => setSlotId(s.id)} />
                          <span className="slot__time">{s.label}</span>
                          <span className="slot__left">{!s.open ? 'too soon' : s.remaining === 0 ? 'full' : `${s.remaining} left`}</span>
                        </label>
                      )
                    })}
                  </div>
                )}
              </div>
            ) : (
              <p className="muted">
                {q.speed === 'express'
                  ? 'A rider collects within 90 minutes, Monday to Saturday before 18:00.'
                  : 'A rider collects in the next free slot today.'}
              </p>
            )}
          </fieldset>

          <fieldset className="panel">
            <legend>Who</legend>
            <div className="field-pair">
              <label className={`field${errorFor('sender') ? ' has-error' : ''}`}>
                <span>Sender</span>
                {errorFor('sender') && <span className="field__error">{errorFor('sender')}</span>}
                <input id="sender" value={sender} onChange={(e) => setSender(e.target.value)} autoComplete="organization" maxLength={80} aria-invalid={Boolean(errorFor('sender'))} />
              </label>
              <label className={`field${errorFor('recipient') ? ' has-error' : ''}`}>
                <span>Recipient</span>
                {errorFor('recipient') && <span className="field__error">{errorFor('recipient')}</span>}
                <input id="recipient" value={recipient} onChange={(e) => setRecipient(e.target.value)} maxLength={80} aria-invalid={Boolean(errorFor('recipient'))} />
              </label>
            </div>
            <label className="field">
              <span>Notes for the rider (optional)</span>
              <textarea value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={240} rows={2} />
            </label>
          </fieldset>

          {result && <PriceTicket price={result.price} size={q.size} speed={q.speed} climb={result.route.climb_m} />}

          {submitError && (
            <p className="inline-error" role="alert">
              {submitError}
            </p>
          )}
          <button type="submit" className="button button--primary button--wide" disabled={submitting}>
            {submitting ? 'Booking…' : 'Book this delivery'}
          </button>
        </div>
      </form>
    </div>
  )
}
