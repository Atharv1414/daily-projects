import { toneOf } from '../data/station.js'
import { MINUTES_PER_DAY } from '../lib/time.js'

const SIZE = 320
const C = SIZE / 2
const R = 128
const STROKE = 34

function point(minute, radius) {
  const angle = (minute / MINUTES_PER_DAY) * 2 * Math.PI - Math.PI / 2
  return [C + radius * Math.cos(angle), C + radius * Math.sin(angle)]
}

function arc(from, to, radius) {
  const [x1, y1] = point(from, radius)
  const [x2, y2] = point(to, radius)
  const large = to - from > MINUTES_PER_DAY / 2 ? 1 : 0
  return `M ${x1} ${y1} A ${radius} ${radius} 0 ${large} 1 ${x2} ${y2}`
}

/** A 24-hour clock face with each programme as an arc: the shape of a day on air at a glance. */
export default function DayWheel({ broadcasts, dayStart, nowMinuteOfDay, label }) {
  return (
    <figure className="wheel">
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={label}>
        <circle className="wheel__track" cx={C} cy={C} r={R} />
        {broadcasts.map((b) => (
          <path
            key={b.start}
            className={`wheel__arc tone--${toneOf(b.show)}`}
            d={arc(b.start - dayStart + 2, b.end - dayStart - 2, R)}
            strokeWidth={STROKE}
          />
        ))}
        {Array.from({ length: 24 }, (_, h) => {
          const [x1, y1] = point(h * 60, R + STROKE / 2 + 2)
          const [x2, y2] = point(h * 60, R + STROKE / 2 + (h % 6 === 0 ? 12 : 6))
          const [tx, ty] = point(h * 60, R - STROKE / 2 - 14)
          return (
            <g key={h}>
              <line className="wheel__tick" x1={x1} y1={y1} x2={x2} y2={y2} />
              {h % 3 === 0 && (
                <text className="wheel__hour" x={tx} y={ty} textAnchor="middle" dominantBaseline="middle">
                  {String(h).padStart(2, '0')}
                </text>
              )}
            </g>
          )
        })}
        {nowMinuteOfDay !== null && (
          <line className="wheel__hand" x1={C} y1={C} x2={point(nowMinuteOfDay, R + STROKE / 2)[0]} y2={point(nowMinuteOfDay, R + STROKE / 2)[1]} />
        )}
        <circle className="wheel__hub" cx={C} cy={C} r={5} />
      </svg>
      <figcaption className="wheel__key">
        <span className="key key--music">Mostly music</span>
        <span className="key key--speech">Mostly talk</span>
        <span className="key key--overnight">Overnight playlist</span>
      </figcaption>
    </figure>
  )
}
