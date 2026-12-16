import { useId } from 'react'
import { shade, SHADES } from '../lib/yarn.js'

/** Eighteen native radio buttons dressed as dabs of wool. */
export default function ShadePicker({ legend, value, onChange }) {
  const name = useId()
  return (
    <fieldset className="shades">
      <legend>{legend}: <strong>{shade(value).name}</strong></legend>
      <div className="shades__row">
        {SHADES.map((s) => (
          <label key={s.id} className="shades__dab" style={{ '--dab': s.hex }} title={s.name}>
            <input type="radio" name={name} value={s.id} checked={s.id === value} onChange={() => onChange(s.id)} />
            <span className="sr-only">{s.name}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
