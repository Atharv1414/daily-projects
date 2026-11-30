import { useRef, useState } from 'react'
import { Page } from '../components/Layout.jsx'
import { EMPTY_APPLICATION, ROLES, validateApplication } from '../lib/volunteer.js'

const TIMES = { weekdayDay: 'Weekday daytimes', weekdayEvening: 'Weekday evenings', weekend: 'Weekends', overnight: 'Overnight (engineering only)' }
const HINTS = {
  phone: 'Only if you’d rather we rang you.',
  postcode: 'We’re a community station, so we ask where you live.',
  about: 'A show idea, access needs, a record you love. Up to 600 characters.',
}
const FIELD_ORDER = ['name', 'email', 'phone', 'postcode', 'dateOfBirth', 'roles', 'availability', 'about', 'consent']

function Field({ id, label, hint, error, children }) {
  return (
    <div className={error ? 'field field--error' : 'field'}>
      <label htmlFor={id}>{label}</label>
      {hint && (
        <p className="field__hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {error && (
        <p className="field__error" id={`${id}-error`}>
          {error}
        </p>
      )}
      {children}
    </div>
  )
}

function Checks({ name, legend, options, values, error, onChange }) {
  return (
    <fieldset className={error ? 'field field--error' : 'field'} aria-describedby={error ? `${name}-error` : undefined}>
      <legend>{legend}</legend>
      {error && (
        <p className="field__error" id={`${name}-error`}>
          {error}
        </p>
      )}
      <div className="checks">
        {Object.entries(options).map(([id, label]) => (
          <label key={id} className="check">
            <input
              type="checkbox"
              name={name}
              id={`${name}-${id}`}
              checked={values.includes(id)}
              onChange={() => onChange(values.includes(id) ? values.filter((v) => v !== id) : [...values, id])}
            />
            <span>{label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export default function GetInvolvedPage({ today = new Date().toISOString().slice(0, 10) }) {
  const [form, setForm] = useState(EMPTY_APPLICATION)
  const [errors, setErrors] = useState({})
  const [sent, setSent] = useState(null)
  const summary = useRef(null)
  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }))
  const text = (key) => ({
    id: key,
    value: form[key],
    onChange: (e) => set(key)(e.target.value),
    'aria-invalid': errors[key] ? true : undefined,
    'aria-describedby': [errors[key] && `${key}-error`, HINTS[key] && `${key}-hint`].filter(Boolean).join(' ') || undefined,
  })

  const submit = (event) => {
    event.preventDefault()
    const found = validateApplication(form, today)
    setErrors(found)
    if (Object.keys(found).length > 0) {
      requestAnimationFrame(() => summary.current?.focus())
      return
    }
    setSent({ name: form.name.trim().split(/\s+/)[0], roles: form.roles.map((r) => ROLES[r]) })
    setForm(EMPTY_APPLICATION)
  }

  const errorList = FIELD_ORDER.filter((k) => errors[k])

  return (
    <Page title="Get involved" className="involved">
      {(heading) => (
        <>
          <header className="page-head">
            <h1 ref={heading} tabIndex={-1}>
              Get on the radio
            </h1>
            <p className="page-head__lede">
              Everyone on Wharrowdale Radio is a volunteer. Training nights are Tuesdays at 7pm, and you’ll sit in on a live show before you go near a fader.
            </p>
          </header>
          <div className="involved__grid">
            <ol className="steps">
              <li>
                <strong>Tell us about yourself</strong> with the form. It takes about three minutes.
              </li>
              <li>
                <strong>Come to a training night.</strong> Studio basics, the law on what you can say on air, and a go on the desk.
              </li>
              <li>
                <strong>Shadow a show</strong> for four weeks, then pitch your own or join a team.
              </li>
            </ol>
            {sent ? (
              <div className="sent" role="status">
                <h2 className="section-title">Thanks, {sent.name}</h2>
                <p>
                  This is a demo, so nothing has been sent. On the real station, the volunteer coordinator would email you about {sent.roles.join(', ').toLowerCase()} within a week.
                </p>
                <button type="button" className="button button--quiet" onClick={() => setSent(null)}>
                  Fill in another
                </button>
              </div>
            ) : (
              <form className="form" noValidate onSubmit={submit}>
                {errorList.length > 0 && (
                  <div className="errorsummary" tabIndex={-1} ref={summary} role="alert">
                    <h2>There {errorList.length === 1 ? 'is a problem' : `are ${errorList.length} problems`} with your answers</h2>
                    <ul>
                      {errorList.map((k) => (
                        <li key={k}>
                          <a href={`#${k === 'roles' || k === 'availability' ? `${k}-${Object.keys(k === 'roles' ? ROLES : TIMES)[0]}` : k}`}>{errors[k]}</a>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <Field id="name" label="Your name" error={errors.name}>
                  <input type="text" autoComplete="name" {...text('name')} />
                </Field>
                <Field id="email" label="Email address" error={errors.email}>
                  <input type="email" autoComplete="email" {...text('email')} />
                </Field>
                <Field id="phone" label="Phone (optional)" hint={HINTS.phone} error={errors.phone}>
                  <input type="tel" autoComplete="tel" {...text('phone')} />
                </Field>
                <Field id="postcode" label="Postcode" hint={HINTS.postcode} error={errors.postcode}>
                  <input type="text" autoComplete="postal-code" className="input--short" {...text('postcode')} />
                </Field>
                <Field id="dateOfBirth" label="Date of birth" error={errors.dateOfBirth}>
                  <input type="date" className="input--short" max={today} {...text('dateOfBirth')} />
                </Field>
                <Checks name="roles" legend="What would you like to try?" options={ROLES} values={form.roles} error={errors.roles} onChange={set('roles')} />
                <Checks name="availability" legend="When could you usually come in?" options={TIMES} values={form.availability} error={errors.availability} onChange={set('availability')} />
                <Field id="about" label="Anything we should know? (optional)" hint={HINTS.about} error={errors.about}>
                  <textarea rows={4} {...text('about')} />
                </Field>
                <div className={errors.consent ? 'field field--error' : 'field'}>
                  {errors.consent && (
                    <p className="field__error" id="consent-error">
                      {errors.consent}
                    </p>
                  )}
                  <label className="check">
                    <input
                      type="checkbox"
                      id="consent"
                      checked={form.consent}
                      onChange={(e) => set('consent')(e.target.checked)}
                      aria-describedby={errors.consent ? 'consent-error' : undefined}
                    />
                    <span>Keep my details until you’ve replied, then delete them.</span>
                  </label>
                </div>
                <button type="submit" className="button">
                  Send my details
                </button>
              </form>
            )}
          </div>
        </>
      )}
    </Page>
  )
}
