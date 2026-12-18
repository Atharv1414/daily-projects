/** A number input with − and + buttons. The input stays the source of truth for screen readers. */
export default function Stepper({ id, label, value, min = 1, max = 99, step = 1, onChange }) {
  const set = (v) => onChange(Math.max(min, Math.min(max, v)))
  return (
    <div className="stepper">
      <label htmlFor={id}>{label}</label>
      <div className="stepper__row">
        <button type="button" onClick={() => set(value - step)} disabled={value <= min} aria-label={`Fewer: ${label}`}>−</button>
        <input id={id} type="number" inputMode="numeric" min={min} max={max} step={step} value={value} onChange={(e) => set(Number(e.target.value) || min)} />
        <button type="button" onClick={() => set(value + step)} disabled={value >= max} aria-label={`More: ${label}`}>+</button>
      </div>
    </div>
  )
}
