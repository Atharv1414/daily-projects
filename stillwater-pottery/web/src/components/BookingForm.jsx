// Booking shelf space. Validated against the same rulebook the API uses, with an
// error summary at the top that moves focus, the way a government service form does.

import { useId, useRef, useState } from 'react'

import rules from '@contract/kiln-rules.json'
import { glazesForCone } from '../lib/glazes.js'

const MEMBER_PATTERN = new RegExp(rules.booking.member_reference_pattern)

export function validate(values, firing) {
  const errors = {}
  if (!MEMBER_PATTERN.test(values.member.trim().toUpperCase())) {
    errors.member = 'A member reference looks like SW-0421. Ask at the desk if you have lost yours.'
  }
  const litres = Number(values.litres)
  if (!Number.isFinite(litres) || litres < rules.booking.min_litres) {
    errors.litres = `The smallest booking is ${rules.booking.min_litres} litre.`
  } else if (litres > rules.booking.max_litres_per_member_per_firing) {
    errors.litres = `Members may book up to ${rules.booking.max_litres_per_member_per_firing} litres in one firing.`
  } else if (firing && litres > firing.remaining_litres) {
    errors.litres = `Only ${firing.remaining_litres} litres are left in this firing.`
  }
  const pieces = Number(values.pieces)
  if (!Number.isInteger(pieces) || pieces < 1 || pieces > rules.booking.max_pieces) {
    errors.pieces = `Between 1 and ${rules.booking.max_pieces} pieces, please.`
  }
  if (firing && firing.type === 'bisque' && values.glaze) {
    errors.glaze = 'A bisque firing takes unglazed work. Leave the glaze off.'
  }
  if (values.glaze && firing && firing.type !== 'bisque') {
    const allowed = glazesForCone(firing.cone).some((glaze) => glaze.id === values.glaze)
    if (!allowed) errors.glaze = `That glaze is not rated for cone ${firing.cone}.`
  }
  return errors
}

export default function BookingForm({ firing, onBooked }) {
  const formId = useId()
  const summary = useRef(null)
  const [values, setValues] = useState({ member: '', litres: '6', pieces: '3', glaze: '', note: '' })
  const [errors, setErrors] = useState(null)
  const [booked, setBooked] = useState(null)

  const set = (field) => (event) => setValues({ ...values, [field]: event.target.value })

  const submit = (event) => {
    event.preventDefault()
    const found = validate(values, firing)
    setErrors(found)
    if (Object.keys(found).length) {
      queueMicrotask(() => summary.current?.focus())
      return
    }
    // A reference is made here only so the demo can show one. A real booking would
    // be a POST with an Idempotency-Key, which the API turns into exactly one
    // reservation however many times it arrives.
    const reference = `SF-${Math.random().toString(36).slice(2, 8).toUpperCase().replace(/[OI01]/g, 'X')}`
    const confirmation = { reference, litres: Number(values.litres), member: values.member.toUpperCase() }
    setBooked(confirmation)
    onBooked?.(confirmation)
  }

  if (booked) {
    return (
      <div className="panel" role="status">
        <h3>Space held — {booked.reference}</h3>
        <p>
          {booked.litres} litres for {booked.member} in {firing.kiln_name} on{' '}
          {new Date(firing.starts_at).toLocaleDateString('en-GB', { dateStyle: 'full' })}.
        </p>
        <p className="field__hint">
          Demonstration only: nothing was sent and no space was taken. Bring your work to the
          studio the evening before.
        </p>
        <button type="button" className="button button--quiet" onClick={() => setBooked(null)}>
          Book something else
        </button>
      </div>
    )
  }

  const errorList = errors ? Object.entries(errors) : []

  return (
    <form className="panel" onSubmit={submit} noValidate>
      <h3>Book shelf space in {firing.kiln_name}</h3>
      {errorList.length > 0 && (
        <div className="summary" ref={summary} tabIndex={-1} role="alert">
          <h2>There {errorList.length === 1 ? 'is one problem' : `are ${errorList.length} problems`}</h2>
          <ul>
            {errorList.map(([field, message]) => (
              <li key={field}>
                <a href={`#${formId}-${field}`}>{message}</a>
              </li>
            ))}
          </ul>
        </div>
      )}

      <label className="field" htmlFor={`${formId}-member`}>
        <span>
          Member reference
          <span className="field__hint"> — on your studio card, like SW-0421</span>
        </span>
        <input
          id={`${formId}-member`}
          name="member"
          value={values.member}
          onChange={set('member')}
          autoComplete="off"
          aria-invalid={Boolean(errors?.member)}
        />
        {errors?.member && <span className="field__error">{errors.member}</span>}
      </label>

      <label className="field" htmlFor={`${formId}-litres`}>
        <span>
          Shelf space in litres
          <span className="field__hint"> — {firing.remaining_litres} left in this firing</span>
        </span>
        <input
          id={`${formId}-litres`}
          name="litres"
          type="number"
          min="1"
          max={rules.booking.max_litres_per_member_per_firing}
          value={values.litres}
          onChange={set('litres')}
          aria-invalid={Boolean(errors?.litres)}
        />
        {errors?.litres && <span className="field__error">{errors.litres}</span>}
      </label>

      <label className="field" htmlFor={`${formId}-pieces`}>
        <span>How many pieces</span>
        <input
          id={`${formId}-pieces`}
          name="pieces"
          type="number"
          min="1"
          max={rules.booking.max_pieces}
          value={values.pieces}
          onChange={set('pieces')}
          aria-invalid={Boolean(errors?.pieces)}
        />
        {errors?.pieces && <span className="field__error">{errors.pieces}</span>}
      </label>

      {firing.type !== 'bisque' && (
        <label className="field" htmlFor={`${formId}-glaze`}>
          <span>
            Main glaze
            <span className="field__hint"> — only glazes rated for cone {firing.cone} are listed</span>
          </span>
          <select
            id={`${formId}-glaze`}
            name="glaze"
            value={values.glaze}
            onChange={set('glaze')}
            aria-invalid={Boolean(errors?.glaze)}
          >
            <option value="">Not decided yet</option>
            {glazesForCone(firing.cone).map((glaze) => (
              <option key={glaze.id} value={glaze.id}>
                {glaze.name}
              </option>
            ))}
          </select>
          {errors?.glaze && <span className="field__error">{errors.glaze}</span>}
        </label>
      )}

      <label className="field" htmlFor={`${formId}-note`}>
        <span>
          Anything the packer should know
          <span className="field__hint"> — tall work, lidded pots, glaze near the foot</span>
        </span>
        <textarea
          id={`${formId}-note`}
          name="note"
          rows="3"
          maxLength="200"
          value={values.note}
          onChange={set('note')}
        />
      </label>

      <button type="submit" className="button">
        Hold this space
      </button>
    </form>
  )
}
