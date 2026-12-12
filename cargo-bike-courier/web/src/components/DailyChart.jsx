import { dayLabel } from '../lib/format.js'

const W = 720
const H = 220
const PAD = { left: 36, right: 10, top: 16, bottom: 34 }

/** Deliveries per day (bars) with the seven-day average computed in SQL (line). */
export default function DailyChart({ daily }) {
  if (!daily?.length) return <p className="empty">No deliveries in the last four weeks yet.</p>
  const max = Math.max(...daily.map((d) => d.deliveries), 10)
  const band = (W - PAD.left - PAD.right) / daily.length
  const y = (v) => H - PAD.bottom - (v / max) * (H - PAD.top - PAD.bottom)
  const avg = daily
    .map((d, i) => `${i ? 'L' : 'M'}${(PAD.left + band * (i + 0.5)).toFixed(1)} ${y(d.deliveries_avg7).toFixed(1)}`)
    .join(' ')
  const ticks = [0, Math.round(max / 2), max]
  return (
    <figure className="daily">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby="daily-caption">
        {ticks.map((t) => (
          <g key={t} className="daily__grid">
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} />
            <text x={PAD.left - 6} y={y(t) + 4} textAnchor="end">
              {t}
            </text>
          </g>
        ))}
        {daily.map((d, i) => (
          <rect
            key={d.day}
            className="daily__bar"
            x={PAD.left + band * i + band * 0.18}
            width={band * 0.64}
            y={y(d.deliveries)}
            height={y(0) - y(d.deliveries)}
            rx="2"
          />
        ))}
        <path className="daily__avg" d={avg} />
        {daily.map((d, i) =>
          i % 7 === 0 || i === daily.length - 1 ? (
            <text key={d.day} className="daily__label" x={PAD.left + band * (i + 0.5)} y={H - 10} textAnchor="middle">
              {dayLabel(d.day)}
            </text>
          ) : null,
        )}
      </svg>
      <figcaption id="daily-caption">
        Deliveries per day over the last four weeks (bars) and the seven-day average (line). Sundays are closed.
      </figcaption>
      <details className="daily__table">
        <summary>Show the numbers</summary>
        <table>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col">Deliveries</th>
              <th scope="col">7-day average</th>
              <th scope="col">On time</th>
            </tr>
          </thead>
          <tbody>
            {daily.map((d) => (
              <tr key={d.day}>
                <th scope="row">{dayLabel(d.day)}</th>
                <td>{d.deliveries}</td>
                <td>{d.deliveries_avg7.toFixed(1)}</td>
                <td>{d.on_time}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  )
}
