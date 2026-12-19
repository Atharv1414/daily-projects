import { percent } from '../lib/format.js'

/** A progress bar with the threshold marked on it. value and threshold are shares (0 to 1+). */
export default function Meter({ label, value, threshold, detail, max = 1 }) {
  const fill = Math.min(1, value / max)
  const mark = Math.min(1, threshold / max)
  const met = value >= threshold - 1e-9
  return (
    <div className={`meter${met ? ' meter--met' : ''}`}>
      <div className="meter__head">
        <span className="meter__label">{label}</span>
        <span className="meter__value">{percent(value, 1)}</span>
      </div>
      <div
        className="meter__track"
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={Math.round(max * 100)}
        aria-valuenow={Math.round(value * 100)}
        aria-valuetext={`${percent(value, 1)}, threshold ${percent(threshold)}${met ? ', met' : ''}`}
      >
        <span className="meter__fill" style={{ width: `${fill * 100}%` }} />
        <span className="meter__mark" style={{ left: `${mark * 100}%` }} />
      </div>
      <p className="meter__detail">{detail}</p>
    </div>
  )
}
