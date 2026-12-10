import { useId, useState } from 'react'
import { request, useResource } from '../api.js'
import { crossingRisk, VERDICTS } from '../lib/crossing.js'
import { Loading, Problem } from './Layout.jsx'

const whole = (text, min, max) => {
  const n = Number(text)
  return text.trim() !== '' && Number.isInteger(n) && n >= min && n <= max ? n : null
}

export default function ReturnForm({ loan, line, card, onDone, onCancel }) {
  const id = useId()
  const { data: variety, error: loadError, reload } = useResource(`/varieties/${line.variety}`)
  const [form, setForm] = useState({ packets: '', plants: '', near: '', metres: '', covered: false, note: '' })
  const [errors, setErrors] = useState({})
  const [problem, setProblem] = useState(null)
  const [busy, setBusy] = useState(false)
  if (loadError) return <Problem error={loadError} onRetry={reload} />
  if (!variety) return <Loading label="Finding the notes for this variety" />

  const set = (name) => (event) => {
    const value = event.target.type === 'checkbox' ? event.target.checked : event.target.value
    setForm((f) => ({ ...f, [name]: value }))
    setErrors((e) => ({ ...e, [name]: undefined }))
  }
  const plants = whole(form.plants, 1, 500)
  const metres = form.near === 'yes' ? whole(form.metres, 0, 5000) : null
  const answered = plants !== null && (form.near === 'no' || metres !== null)
  const verdict = answered
    ? crossingRisk(variety, { plants, nearest_m: metres, protected: form.near === 'yes' && form.covered })
    : null

  async function submit(event) {
    event.preventDefault()
    const found = {
      packets: whole(form.packets, 1, 40) === null && 'Enter how many packets you have, from 1 to 40.',
      plants: plants === null && 'Enter how many plants you saved seed from.',
      near: !form.near && 'Tell us whether another variety flowered nearby.',
      metres: form.near === 'yes' && metres === null && 'Enter a distance in metres. A guess is fine.',
    }
    const first = Object.keys(found).find((name) => found[name])
    setErrors(found)
    if (first) {
      document.getElementById(first === 'near' ? `${id}-near-no` : `${id}-${first}`)?.focus()
      return
    }
    setBusy(true)
    setProblem(null)
    try {
      const body = {
        variety: line.variety,
        packets: Number(form.packets),
        plants,
        nearest_m: metres,
        protected: form.near === 'yes' && form.covered,
        note: form.note,
      }
      onDone(await request(`/loans/${loan.id}/returns`, { method: 'POST', body, card }))
    } catch (error) {
      setProblem(error)
      setBusy(false)
    }
  }

  const field = (name, label, props = {}) => (
    <div className="field">
      <label htmlFor={`${id}-${name}`}>{label}</label>
      {errors[name] && (
        <p id={`${id}-${name}-error`} className="field__error">
          {errors[name]}
        </p>
      )}
      <input
        id={`${id}-${name}`}
        value={form[name]}
        onChange={set(name)}
        aria-invalid={errors[name] ? true : undefined}
        aria-describedby={errors[name] ? `${id}-${name}-error` : undefined}
        {...props}
      />
    </div>
  )

  return (
    <form className="form return" onSubmit={submit} noValidate aria-label={`Return ${line.name}`}>
      <h3>Bring back {line.name}</h3>
      <p>{variety.saving}</p>
      {field('packets', 'Packets of seed', { inputMode: 'numeric', className: 'short' })}
      {field('plants', 'Plants the seed came from', { inputMode: 'numeric', className: 'short' })}
      <fieldset className="field" aria-describedby={errors.near ? `${id}-near-error` : undefined}>
        <legend>Did another {variety.crop.toLowerCase()} flower nearby at the same time?</legend>
        {errors.near && (
          <p id={`${id}-near-error`} className="field__error">
            {errors.near}
          </p>
        )}
        {[
          ['no', 'No, not that I know of'],
          ['yes', 'Yes'],
        ].map(([value, label]) => (
          <label key={value} className="choice">
            <input
              type="radio"
              name={`${id}-near`}
              id={`${id}-near-${value}`}
              value={value}
              checked={form.near === value}
              onChange={set('near')}
            />
            {label}
          </label>
        ))}
      </fieldset>
      {form.near === 'yes' && (
        <div className="return__more">
          {field('metres', 'How far away, in metres?', { inputMode: 'numeric', className: 'short' })}
          <label className="choice">
            <input type="checkbox" checked={form.covered} onChange={set('covered')} />I bagged, caged or hand-pollinated
            the flowers
          </label>
        </div>
      )}
      {field('note', 'Anything future growers should know? (optional)', { maxLength: 280 })}
      <div role="status">
        {verdict && (
          <div className={`verdict verdict--${verdict.level}`}>
            <p>
              <strong>{VERDICTS[verdict.level]}</strong>
            </p>
            {verdict.reasons.map((r) => (
              <p key={r}>{r}</p>
            ))}
          </div>
        )}
      </div>
      {problem && <Problem error={problem} />}
      <div className="form__actions">
        <button type="submit" className="button" disabled={busy}>
          {busy ? 'Recording' : 'Record this harvest'}
        </button>
        <button type="button" className="button button--line" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  )
}
