/**
 * The workshop's next twelve weeks as bars of booked and free bench hours. With `onPick`
 * each week is a radio button; weeks too soon or too full for this job are disabled.
 */
import { hours, weekLabel } from '../lib/format.js'

function status(week, hoursTenths) {
  if (!week.offered) return 'too soon'
  if (hoursTenths && !week.fits) return 'full'
  if (week.utilisation_permille >= 900) return 'nearly full'
  return 'open'
}

export default function CapacityChart({ report, picked, onPick, name = 'week' }) {
  const max = Math.max(...report.weeks.map((w) => w.capacity_tenths))
  const Tag = onPick ? 'fieldset' : 'div'
  return (
    <Tag className="capacity">
      {onPick ? <legend>Choose your workshop week</legend> : null}
      <ol className="capacity__weeks">
        {report.weeks.map((w) => {
          const label = status(w, report.hours_tenths)
          const disabled = !w.offered || (report.hours_tenths > 0 && !w.fits)
          const booked = (w.booked_tenths / max) * 100
          const need = report.hours_tenths && w.fits ? Math.min((report.hours_tenths / max) * 100, 100 - booked) : 0
          const body = (
            <>
              <span className="capacity__bar" aria-hidden="true">
                <span className="capacity__booked" style={{ height: `${booked}%` }} />
                {need ? <span className="capacity__need" style={{ height: `${need}%`, bottom: `${booked}%` }} /> : null}
              </span>
              <span className="capacity__date">{weekLabel(w.week_start)}</span>
              <span className={`capacity__status capacity__status--${label.replace(' ', '-')}`}>{label}</span>
              <span className="visually-hidden">
                , {hours(w.free_tenths)} free of {hours(w.capacity_tenths)}
              </span>
            </>
          )
          return (
            <li key={w.week_start} className={disabled ? 'capacity__week is-disabled' : 'capacity__week'}>
              {onPick ? (
                <label>
                  <input type="radio" name={name} value={w.week_start} disabled={disabled} checked={picked === w.week_start}
                    onChange={() => onPick(w.week_start)} />
                  {body}
                </label>
              ) : (
                body
              )}
            </li>
          )
        })}
      </ol>
    </Tag>
  )
}
