import { useEffect, useState } from 'react'

/**
 * A whole-number input that lets you clear it and type freely; the parent only sees valid
 * integers. Problems from the engine are shown under the field and announced.
 */
export default function NumberField({ id, label, value, onChange, error, min = 0, max = 10000, step = 10, unit = 'mm' }) {
  const [text, setText] = useState(String(value))
  useEffect(() => setText(String(value)), [value])
  const errorId = `${id}-error`
  return (
    <div className={error ? 'field field--error' : 'field'}>
      <label htmlFor={id}>{label}</label>
      <span className="field__unit">
        <input id={id} type="number" inputMode="numeric" min={min} max={max} step={step} value={text}
          aria-invalid={error ? true : undefined} aria-describedby={error ? errorId : undefined}
          onChange={(e) => {
            setText(e.target.value)
            const n = Number.parseInt(e.target.value, 10)
            if (Number.isFinite(n) && n >= min && n <= max) onChange(n)
          }}
          onBlur={() => setText(String(value))} />
        <span aria-hidden="true">{unit}</span>
      </span>
      {error ? (
        <p className="field__error" id={errorId}>
          {error}
        </p>
      ) : null}
    </div>
  )
}
