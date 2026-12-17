import { useEffect, useMemo, useRef, useState } from 'react'
import { fieldErrors, request, useResource } from '../api.js'
import Field from '../components/Field.jsx'
import Stepper from '../components/Stepper.jsx'
import { thousands } from '../lib/format.js'
import { LIMITS, STEPS, lengthNote, stepErrors } from '../lib/words.js'
import { Link, setSearchParam, useSearchParam } from '../router.jsx'
import { clearDraft, loadDraft, saveDraft } from '../session.js'

const EMPTY = { window: '', title: '', genre: '', words: '', pitch: '', opening: '', author_name: '', email: '', consent: false }
const STEP_OF = { window: 'book', title: 'book', genre: 'book', words: 'book', pitch: 'book', opening: 'pages', author_name: 'check', email: 'check', consent: 'check' }

function newKey() {
  return globalThis.crypto?.randomUUID?.() ?? `k-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export default function Submit() {
  const { data: windows, status } = useResource('/windows')
  const open = useMemo(() => (windows ?? []).filter((w) => w.state === 'open'), [windows])
  const stepParam = useSearchParam('step')
  const step = STEPS.some((s) => s.id === stepParam) ? stepParam : 'book'
  const [draft, setDraft] = useState(() => ({ ...EMPTY, ...loadDraft() }))
  const [errors, setErrors] = useState({})
  const [sending, setSending] = useState(false)
  const [sent, setSent] = useState(null)
  const [problem, setProblem] = useState('')
  const key = useRef(newKey())
  const heading = useRef(null)

  useEffect(() => saveDraft(draft), [draft])
  useEffect(() => {
    if (!draft.window && open.length === 1) setDraft((d) => ({ ...d, window: open[0].id }))
  }, [open, draft.window])
  useEffect(() => {
    heading.current?.focus()
  }, [step, sent])

  const window = open.find((w) => w.id === draft.window)
  const index = STEPS.findIndex((s) => s.id === step)
  const done = STEPS.slice(0, index).map((s) => s.id)
  const set = (name) => (event) => {
    const value = event.target.type === 'checkbox' ? event.target.checked : event.target.value
    setDraft((d) => ({ ...d, [name]: value }))
    setErrors((e) => ({ ...e, [name]: undefined }))
  }

  function go(id) {
    setErrors({})
    setProblem('')
    setSearchParam('step', id === 'book' ? null : id)
  }

  async function next(event) {
    event.preventDefault()
    const found = stepErrors(step, draft, open)
    setErrors(found)
    if (Object.keys(found).length) {
      document.getElementById(Object.keys(found)[0])?.focus()
      return
    }
    if (step !== 'check') return go(STEPS[index + 1].id)
    setSending(true)
    setProblem('')
    try {
      const response = await request('/submissions', {
        method: 'POST',
        key: key.current,
        body: { ...draft, words: Number(draft.words) },
      })
      setSent(response)
      clearDraft()
    } catch (error) {
      const byField = fieldErrors(error)
      setErrors(byField)
      setProblem(error.message)
      const first = Object.keys(byField)[0]
      if (first && STEP_OF[first] && STEP_OF[first] !== step) go(STEP_OF[first])
    } finally {
      setSending(false)
    }
  }

  if (sent) {
    return (
      <section className="page page--narrow">
        <div className="sent">
          <svg className="sent__mark" viewBox="0 0 48 48" aria-hidden="true">
            <circle cx="24" cy="24" r="22" fill="none" stroke="currentColor" strokeWidth="3" />
            <path d="M14 25 L21 32 L35 17" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" />
          </svg>
          <h1 tabIndex={-1} ref={heading}>
            Thank you. Your pages are with us.
          </h1>
          <p>Keep these two codes. They are the only way to check on or withdraw your submission, and we show the token only once.</p>
          <dl className="codes">
            <div>
              <dt>Reference</dt>
              <dd className="codes__value">{sent.ref}</dd>
            </div>
            <div>
              <dt>Private token</dt>
              <dd className="codes__value">{sent.token}</dd>
            </div>
          </dl>
          <p>
            <Link to="/status" className="button button--primary">
              Check its status
            </Link>
          </p>
        </div>
      </section>
    )
  }

  const pitch = lengthNote(draft.pitch, LIMITS.pitch)
  const opening = lengthNote(draft.opening, LIMITS.opening)
  return (
    <section className="page page--form">
      <header className="page__head">
        <p className="eyebrow">{window ? `${window.name} · ${window.remaining} places left` : 'Submit'}</p>
        <h1 tabIndex={-1} ref={heading}>
          {STEPS[index].label}
        </h1>
      </header>
      <Stepper current={step} done={done} onGo={go} />
      {status === 'loading' && <p className="loading">Checking which windows are open…</p>}
      {status === 'ready' && open.length === 0 && (
        <p className="notice">No window is open right now. The next one opens on 1 September.</p>
      )}
      {problem && (
        <div className="notice notice--error" role="alert">
          {problem}
        </div>
      )}
      <form className="form" onSubmit={next} noValidate>
        {step === 'book' && (
          <>
            <Field id="window" label="Submission window" error={errors.window}>
              {(props) => (
                <select {...props} value={draft.window} onChange={set('window')}>
                  <option value="">Choose…</option>
                  {open.map((w) => (
                    <option key={w.id} value={w.id}>
                      {w.name}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            <Field id="title" label="Title" hint="A working title is fine." error={errors.title}>
              {(props) => <input {...props} value={draft.title} onChange={set('title')} autoComplete="off" />}
            </Field>
            <fieldset className={`chips ${errors.genre ? 'chips--error' : ''}`} aria-describedby={errors.genre ? 'genre-error' : undefined}>
              <legend className="field__label">What kind of book is it?</legend>
              <div className="chips__row">
                {(window?.genres ?? ['Literary fiction', 'Nature writing', 'Short stories', 'Memoir']).map((g, i) => (
                  <label key={g} className="chip">
                    <input
                      type="radio"
                      name="genre"
                      id={i === 0 ? 'genre' : undefined}
                      value={g}
                      checked={draft.genre === g}
                      onChange={set('genre')}
                    />
                    <span>{g}</span>
                  </label>
                ))}
              </div>
              {errors.genre && (
                <p className="field__error" id="genre-error">
                  {errors.genre}
                </p>
              )}
            </fieldset>
            <Field id="words" label="Length of the finished book, in words" hint="We read finished books of 40,000 to 180,000 words." error={errors.words}>
              {(props) => <input {...props} inputMode="numeric" value={draft.words} onChange={set('words')} />}
            </Field>
            <Field id="pitch" label="Pitch" hint="What is it about, and why should a reader care? Up to 300 words." error={errors.pitch} counter={pitch}>
              {(props) => <textarea {...props} rows={5} value={draft.pitch} onChange={set('pitch')} />}
            </Field>
          </>
        )}
        {step === 'pages' && (
          <Field
            id="opening"
            label="Your opening pages"
            hint="Paste the start of the book, up to 3,000 words. Plain text is fine; we keep your paragraphs."
            error={errors.opening}
            counter={opening}
          >
            {(props) => <textarea {...props} className="manuscript-input" rows={16} value={draft.opening} onChange={set('opening')} />}
          </Field>
        )}
        {step === 'check' && (
          <>
            <div className="summary">
              <h2 className="summary__title">{draft.title || 'Untitled'}</h2>
              <p>
                {draft.genre} · {draft.words ? thousands(Number(draft.words)) : '?'} words · opening of{' '}
                {thousands(opening.n)} words
              </p>
            </div>
            <Field id="author_name" label="Your name" hint="Only editors see it, after your pages have been read." error={errors.author_name}>
              {(props) => <input {...props} value={draft.author_name} onChange={set('author_name')} autoComplete="name" />}
            </Field>
            <Field id="email" label="Email" error={errors.email}>
              {(props) => <input {...props} type="email" value={draft.email} onChange={set('email')} autoComplete="email" />}
            </Field>
            <div className={`check ${errors.consent ? 'check--error' : ''}`}>
              <input
                id="consent"
                type="checkbox"
                checked={draft.consent}
                onChange={set('consent')}
                aria-describedby={errors.consent ? 'consent-error' : undefined}
              />
              <label htmlFor="consent">This is my own work, and it hasn&rsquo;t been published as a book.</label>
              {errors.consent && (
                <p className="field__error" id="consent-error">
                  {errors.consent}
                </p>
              )}
            </div>
          </>
        )}
        <div className="form__actions">
          {index > 0 && (
            <button type="button" className="button button--quiet" onClick={() => go(STEPS[index - 1].id)}>
              Back
            </button>
          )}
          <button type="submit" className="button button--primary" disabled={sending}>
            {step === 'check' ? (sending ? 'Sending…' : 'Send my submission') : 'Continue'}
          </button>
        </div>
      </form>
    </section>
  )
}
