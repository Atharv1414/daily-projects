import { useId, useRef, useState } from 'react'
import { request } from '../api.js'
import { setCard } from '../lib/card.js'

export default function CardForm({ children }) {
  const id = useId()
  const input = useRef(null)
  const [value, setValue] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault()
    const card = value.trim().toUpperCase()
    const fail = (message) => {
      setError(message)
      input.current?.focus()
    }
    if (!/^HAV-[A-Z]{4}-\d{4}$/.test(card)) {
      fail('Card numbers look like HAV-FERN-2041.')
      return
    }
    setBusy(true)
    try {
      await request('/me', { card })
      setCard(card)
    } catch (problem) {
      fail(problem.message)
      setBusy(false)
    }
  }

  return (
    <form className="form card-form" onSubmit={submit} noValidate>
      {children}
      <div className="field">
        <label htmlFor={id}>Library card number</label>
        <p id={`${id}-hint`} className="field__hint">
          For this demo, use HAV-FERN-2041, or HAV-DESK-0001 to sit at the librarian&apos;s desk.
        </p>
        {error && (
          <p id={`${id}-error`} className="field__error" role="alert">
            {error}
          </p>
        )}
        <input
          ref={input}
          id={id}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck="false"
          aria-invalid={error ? true : undefined}
          aria-describedby={`${id}-hint${error ? ` ${id}-error` : ''}`}
        />
      </div>
      <button type="submit" className="button" disabled={busy}>
        {busy ? 'Checking your card' : 'Use this card'}
      </button>
    </form>
  )
}
