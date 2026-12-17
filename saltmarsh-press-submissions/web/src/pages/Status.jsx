import { useRef, useState } from 'react'
import { request } from '../api.js'
import { longDate, normaliseRef, normaliseToken } from '../lib/format.js'

export default function Status() {
  const [ref, setRef] = useState('')
  const [token, setToken] = useState('')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const resultHeading = useRef(null)

  async function call(path) {
    setBusy(true)
    setError('')
    try {
      const data = await request(path, { method: 'POST', body: { ref: normaliseRef(ref), token: normaliseToken(token) } })
      setResult(data)
      setConfirming(false)
      setTimeout(() => resultHeading.current?.focus(), 0)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  const canWithdraw = result && !['Not for us', 'Offer made', 'Withdrawn'].includes(result.status.label)
  return (
    <section className="page page--narrow">
      <header className="page__head">
        <p className="eyebrow">For authors</p>
        <h1>Check a submission</h1>
        <p className="page__lede">Use the reference and private token you were given when you sent your pages.</p>
      </header>
      <form
        className="form form--codes"
        onSubmit={(e) => {
          e.preventDefault()
          call('/status')
        }}
      >
        <div className="field">
          <label className="field__label" htmlFor="ref">
            Reference
          </label>
          <input
            id="ref"
            className="code-input"
            value={ref}
            onChange={(e) => setRef(e.target.value)}
            onBlur={() => ref && setRef(normaliseRef(ref))}
            placeholder="SPRING-0172"
            autoComplete="off"
            spellCheck="false"
            required
          />
        </div>
        <div className="field">
          <label className="field__label" htmlFor="token">
            Private token
          </label>
          <input
            id="token"
            className="code-input code-input--segmented"
            value={token}
            onChange={(e) => setToken(normaliseToken(e.target.value))}
            placeholder="K7QP-M2XW"
            autoComplete="off"
            spellCheck="false"
            maxLength={9}
            required
          />
        </div>
        <button type="submit" className="button button--primary" disabled={busy}>
          {busy ? 'Looking…' : 'Show its status'}
        </button>
      </form>
      {error && (
        <p className="notice notice--error" role="alert">
          {error}
        </p>
      )}
      {result && (
        <article className="status" aria-labelledby="status-title">
          <p className="eyebrow">
            {result.ref} · {result.genre}
          </p>
          <h2 id="status-title" tabIndex={-1} ref={resultHeading}>
            {result.title}
          </h2>
          <p className="status__now">
            <strong>{result.status.label}.</strong> {result.status.explanation}
          </p>
          <ol className="timeline">
            {result.timeline.map((t) => (
              <li key={t.label} className="timeline__item">
                <span className="timeline__label">{t.label}</span>
                <time dateTime={t.on}>{longDate(t.on)}</time>
              </li>
            ))}
          </ol>
          {canWithdraw && !confirming && (
            <button type="button" className="button button--quiet" onClick={() => setConfirming(true)}>
              Withdraw this submission
            </button>
          )}
          {confirming && (
            <div className="confirm" role="group" aria-label="Confirm withdrawal">
              <p>Withdraw &ldquo;{result.title}&rdquo;? Readers will stop reading it, and this can&rsquo;t be undone.</p>
              <button type="button" className="button button--danger" onClick={() => call('/withdraw')}>
                Yes, withdraw it
              </button>
              <button type="button" className="button button--quiet" onClick={() => setConfirming(false)}>
                Keep it
              </button>
            </div>
          )}
        </article>
      )}
    </section>
  )
}
