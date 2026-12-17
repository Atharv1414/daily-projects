import { useState } from 'react'
import { request } from '../api.js'
import { saveToken } from '../session.js'

/** Token sign-in shared by the reading desk and the editor's desk. */
export default function SignIn({ title, lede, demo, onSignedIn }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault()
    setError('')
    try {
      const me = await request('/me', { token: token.trim() })
      saveToken(token.trim())
      onSignedIn(token.trim(), me)
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <section className="page page--narrow">
      <header className="page__head">
        <p className="eyebrow">For the press</p>
        <h1>{title}</h1>
        <p className="page__lede">{lede}</p>
      </header>
      <form className="form" onSubmit={submit}>
        <div className="field">
          <label className="field__label" htmlFor="token">
            Your token
          </label>
          <p className="field__hint" id="token-hint">
            For this demo, try <code>{demo}</code>.
          </p>
          <input
            id="token"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            aria-describedby="token-hint"
            autoComplete="off"
            spellCheck="false"
            required
          />
        </div>
        {error && (
          <p className="notice notice--error" role="alert">
            {error}
          </p>
        )}
        <button className="button button--primary" type="submit">
          Sign in
        </button>
      </form>
    </section>
  )
}
