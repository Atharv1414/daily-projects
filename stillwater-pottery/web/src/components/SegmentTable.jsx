// The programme as the kiln controller sees it: climb to, how fast, how long to hold.

import { limits } from '../lib/firing.js'

export default function SegmentTable({ segments, onChange, onRemove, onAdd }) {
  const update = (index, field, raw) => {
    const value = Number(raw)
    if (!Number.isFinite(value)) return
    onChange(segments.map((segment, i) => (i === index ? { ...segment, [field]: value } : segment)))
  }

  return (
    <>
      <table className="segments">
        <caption className="visually-hidden">
          The kiln programme: each row climbs to a temperature at a rate, then holds.
        </caption>
        <thead>
          <tr>
            <th scope="col">Step</th>
            <th scope="col">Climb to °C</th>
            <th scope="col">°C per hour</th>
            <th scope="col">Hold (min)</th>
            <th scope="col"><span className="visually-hidden">Remove</span></th>
          </tr>
        </thead>
        <tbody>
          {segments.map((segment, index) => (
            <tr key={`segment-${index}`}>
              <th scope="row">{index + 1}</th>
              <td>
                <label className="visually-hidden" htmlFor={`to-${index}`}>
                  Step {index + 1} climbs to, in degrees
                </label>
                <input
                  id={`to-${index}`}
                  type="number"
                  min="20"
                  max={limits.max_peak_c}
                  step="5"
                  value={segment.to}
                  onChange={(event) => update(index, 'to', event.target.value)}
                />
              </td>
              <td>
                <label className="visually-hidden" htmlFor={`rate-${index}`}>
                  Step {index + 1} rate, in degrees per hour
                </label>
                <input
                  id={`rate-${index}`}
                  type="number"
                  min="5"
                  max={limits.max_rate_c_per_hour}
                  step="5"
                  value={segment.rate}
                  onChange={(event) => update(index, 'rate', event.target.value)}
                />
              </td>
              <td>
                <label className="visually-hidden" htmlFor={`hold-${index}`}>
                  Step {index + 1} hold, in minutes
                </label>
                <input
                  id={`hold-${index}`}
                  type="number"
                  min="0"
                  max={limits.max_hold_minutes}
                  step="5"
                  value={segment.hold}
                  onChange={(event) => update(index, 'hold', event.target.value)}
                />
              </td>
              <td>
                <button
                  type="button"
                  className="button button--quiet"
                  onClick={() => onRemove(index)}
                  disabled={segments.length <= 1}
                  aria-label={`Remove step ${index + 1}`}
                >
                  Remove
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="button-row">
        <button
          type="button"
          className="button"
          onClick={onAdd}
          disabled={segments.length >= limits.max_segments}
        >
          Add a step
        </button>
      </div>
    </>
  )
}
