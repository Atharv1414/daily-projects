import { useId, useState } from 'react'
import { normalisePostcode } from '../lib/format.js'
import { useRouter } from '../lib/router.jsx'

/** Postcode search that goes to /check?postcode=..., so a result can be shared. */
export default function PostcodeForm({ initial = '', label = 'Your postcode', button = 'Check my address' }) {
  const id = useId()
  const { navigate } = useRouter()
  const [value, setValue] = useState(initial)
  const [error, setError] = useState('')
  return (
    <form
      className="postcode"
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        const postcode = normalisePostcode(value)
        if (!postcode) {
          setError('Enter a full postcode, like BC2 4TL.')
          return
        }
        setError('')
        navigate(`/check?postcode=${encodeURIComponent(postcode)}`)
      }}
    >
      <label htmlFor={id} className="postcode__label">
        {label}
      </label>
      <div className="postcode__row">
        <input
          id={id}
          className="postcode__input"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          autoComplete="postal-code"
          inputMode="text"
          aria-invalid={error ? 'true' : undefined}
          aria-describedby={error ? `${id}-error` : `${id}-hint`}
          placeholder="BC2 4TL"
        />
        <button type="submit" className="button button--strand">
          {button}
        </button>
      </div>
      {error ? (
        <p id={`${id}-error`} className="field-error" role="alert">
          {error}
        </p>
      ) : (
        <p id={`${id}-hint`} className="postcode__hint">
          Brindlecombe postcodes start BC1 to BC4.
        </p>
      )}
    </form>
  )
}
