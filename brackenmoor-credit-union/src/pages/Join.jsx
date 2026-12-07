import { useEffect, useId, useRef, useState } from 'react'
import { STEPS, checkBond, referenceFor, validateStep } from '../lib/membership.js'
import { pounds } from '../lib/money.js'
import { today } from './Save.jsx'

const EMPTY = {
  firstName: '', lastName: '', dob: '', email: '', phone: '',
  relation: '', postcode: '', employer: '',
  deposit: '10', frequency: 'monthly', payroll: false,
  terms: false,
}

const LABELS = {
  firstName: 'First name', lastName: 'Last name', dob: 'Date of birth', email: 'Email', phone: 'Phone (optional)',
  relation: 'Do you live or work here?', postcode: 'Postcode', employer: 'Where you work or study',
  deposit: 'First deposit', frequency: 'How often you will save', terms: 'Member rules',
}

function Field({ name, values, errors, onChange, type = 'text', hint, autoComplete, inputMode }) {
  const id = `join-${name}`
  const describedBy = [hint && `${id}-hint`, errors[name] && `${id}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div className={`field ${errors[name] ? 'has-error' : ''}`}>
      <label htmlFor={id}>{LABELS[name]}</label>
      {hint && <p className="field__hint" id={`${id}-hint`}>{hint}</p>}
      {errors[name] && <p className="field__error" id={`${id}-error`}><span className="visually-hidden">Error: </span>{errors[name]}</p>}
      <input id={id} name={name} type={type} value={values[name]} autoComplete={autoComplete} inputMode={inputMode}
        aria-invalid={errors[name] ? 'true' : undefined} aria-describedby={describedBy}
        onChange={(e) => onChange(name, e.target.value)} />
    </div>
  )
}

function PostcodeCheck() {
  const [postcode, setPostcode] = useState('')
  const [result, setResult] = useState(null)
  const id = useId()
  return (
    <form className="bondcheck" onSubmit={(e) => { e.preventDefault(); setResult(checkBond({ postcode, relation: 'live' })) }}>
      <label htmlFor={id}>Quick check: your postcode</label>
      <div className="bondcheck__row">
        <input id={id} value={postcode} onChange={(e) => setPostcode(e.target.value)} autoComplete="postal-code" placeholder="BK3 2LT" />
        <button type="submit" className="button button--quiet">Check</button>
      </div>
      {result && <p role="status" className={result.ok ? 'bondcheck__ok' : 'bondcheck__no'}>{result.message}</p>}
    </form>
  )
}

export default function Join() {
  const [values, setValues] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [step, setStep] = useState(0)
  const [done, setDone] = useState(null)
  const summary = useRef(null)
  const heading = useRef(null)
  const current = STEPS[step]

  useEffect(() => {
    if (Object.keys(errors).length) summary.current?.focus()
  }, [errors])

  const onChange = (name, value) => {
    setValues((v) => ({ ...v, [name]: value }))
    if (errors[name]) setErrors((e) => { const rest = { ...e }; delete rest[name]; return rest })
  }

  const next = (e) => {
    e.preventDefault()
    const found = validateStep(current.id, values, today())
    setErrors(found)
    if (Object.keys(found).length) return
    if (current.id === 'review') {
      setDone({ reference: referenceFor(values), name: values.firstName.trim() })
      return
    }
    setStep((s) => s + 1)
    requestAnimationFrame(() => heading.current?.focus())
  }

  const back = () => {
    setErrors({})
    setStep((s) => Math.max(0, s - 1))
    requestAnimationFrame(() => heading.current?.focus())
  }

  if (done) {
    return (
      <div className="page page--join">
        <section className="done" aria-labelledby="done-title">
          <h1 id="done-title" tabIndex={-1}>Welcome aboard, {done.name}.</h1>
          <p className="done__ref">Your reference: <strong>{done.reference}</strong></p>
          <p>In the real world we would now check your identity and open your account within two working days. This is a demonstration, so nothing has been sent and nothing was stored.</p>
          <p><a className="button" href="#/save">Plan your first savings jar</a></p>
        </section>
      </div>
    )
  }

  const errorList = Object.entries(errors)
  return (
    <div className="page page--join">
      <header className="page__head">
        <p className="kicker">Membership is £1 to start</p>
        <h1>Join the union in about five minutes.</h1>
        <p className="lede">Anyone who lives or works in Brackenmoor or Ellerdale can join. You become a member and an owner: one member, one vote.</p>
      </header>

      <PostcodeCheck />

      <div className="apply">
        <ol className="steps" aria-label="Application progress">
          {STEPS.map((s, i) => (
            <li key={s.id} className={i === step ? 'is-current' : i < step ? 'is-done' : undefined} aria-current={i === step ? 'step' : undefined}>
              <span className="steps__no" aria-hidden="true">{i + 1}</span> {s.title}
              {i < step && <span className="visually-hidden"> (done)</span>}
            </li>
          ))}
        </ol>

        <form className="apply__form" onSubmit={next} noValidate>
          <h2 ref={heading} tabIndex={-1}>Step {step + 1} of {STEPS.length}: {current.title}</h2>

          {errorList.length > 0 && (
            <div className="notice notice--error" role="alert" tabIndex={-1} ref={summary} aria-labelledby="error-summary-title">
              <h3 id="error-summary-title">There {errorList.length === 1 ? 'is a problem' : `are ${errorList.length} problems`}</h3>
              <ul>
                {errorList.map(([field, message]) => (
                  <li key={field}><a href={`#join-${field}`} onClick={(e) => { e.preventDefault(); document.getElementById(`join-${field}`)?.focus() }}>{message}</a></li>
                ))}
              </ul>
            </div>
          )}

          {current.id === 'about' && (
            <div className="apply__grid">
              <Field name="firstName" values={values} errors={errors} onChange={onChange} autoComplete="given-name" />
              <Field name="lastName" values={values} errors={errors} onChange={onChange} autoComplete="family-name" />
              <Field name="dob" type="date" values={values} errors={errors} onChange={onChange} autoComplete="bday" hint="You need to be 16 or over to apply online." />
              <Field name="email" type="email" values={values} errors={errors} onChange={onChange} autoComplete="email" />
              <Field name="phone" type="tel" values={values} errors={errors} onChange={onChange} autoComplete="tel" />
            </div>
          )}

          {current.id === 'bond' && (
            <div className="apply__grid">
              <fieldset className={`choice ${errors.relation ? 'has-error' : ''}`} aria-describedby={errors.relation ? 'join-relation-error' : undefined}>
                <legend>{LABELS.relation}</legend>
                {errors.relation && <p className="field__error" id="join-relation-error">{errors.relation}</p>}
                {[['live', 'I live here'], ['work', 'I work or study here']].map(([value, label], i) => (
                  <label key={value}>
                    <input type="radio" name="relation" id={i === 0 ? 'join-relation' : undefined} value={value} checked={values.relation === value} onChange={() => onChange('relation', value)} /> {label}
                  </label>
                ))}
              </fieldset>
              <Field name="postcode" values={values} errors={errors} onChange={onChange} autoComplete="postal-code" hint="Home postcode, or your workplace's if you work here." />
              {values.relation === 'work' && <Field name="employer" values={values} errors={errors} onChange={onChange} autoComplete="organization" />}
            </div>
          )}

          {current.id === 'savings' && (
            <div className="apply__grid">
              <Field name="deposit" values={values} errors={errors} onChange={onChange} inputMode="decimal" hint="From £1. This becomes your first savings." />
              <fieldset className="choice">
                <legend>{LABELS.frequency}</legend>
                {[['weekly', 'Weekly'], ['monthly', 'Monthly'], ['when-i-can', 'When I can']].map(([value, label], i) => (
                  <label key={value}>
                    <input type="radio" name="frequency" id={i === 0 ? 'join-frequency' : undefined} value={value} checked={values.frequency === value} onChange={() => onChange('frequency', value)} /> {label}
                  </label>
                ))}
              </fieldset>
              <label className="check">
                <input type="checkbox" checked={values.payroll} onChange={(e) => onChange('payroll', e.target.checked)} />
                Ask my employer about saving straight from my wages (payroll saving)
              </label>
            </div>
          )}

          {current.id === 'review' && (
            <div className="review">
              <dl>
                <div><dt>Name</dt><dd>{values.firstName} {values.lastName}</dd></div>
                <div><dt>Date of birth</dt><dd>{values.dob}</dd></div>
                <div><dt>Email</dt><dd>{values.email}</dd></div>
                <div><dt>Common bond</dt><dd>{values.relation === 'work' ? `Works at ${values.employer}` : 'Lives'} in {checkBond(values).postcode}</dd></div>
                <div><dt>First deposit</dt><dd>{pounds(Math.round(Number(values.deposit) * 100))}, saving {values.frequency.replace(/-/g, ' ')}</dd></div>
              </dl>
              <label className={`check ${errors.terms ? 'has-error' : ''}`}>
                <input type="checkbox" id="join-terms" checked={values.terms} onChange={(e) => onChange('terms', e.target.checked)}
                  aria-describedby={errors.terms ? 'join-terms-error' : undefined} aria-invalid={errors.terms ? 'true' : undefined} />
                I have read the member rules and understand that £1 of my first deposit buys my membership share.
              </label>
              {errors.terms && <p className="field__error" id="join-terms-error">{errors.terms}</p>}
            </div>
          )}

          <div className="apply__actions">
            {step > 0 && <button type="button" className="button button--quiet" onClick={back}>Back</button>}
            <button type="submit" className="button">{current.id === 'review' ? 'Send application' : 'Continue'}</button>
          </div>
        </form>
      </div>
    </div>
  )
}
