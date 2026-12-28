import { schedule } from '../evening/planner.js'

const HEIGHT = 120
const clock = (minute) => {
  const total = 19 * 60 + 30 + minute
  return `${Math.floor(total / 60) - 12}.${String(total % 60).padStart(2, '0')}`
}

/** How tired everybody gets. Width is time and height is puff, so a flat evening looks flat. */
export default function EnergyCurve({ ids, minutes }) {
  const { items, minutes: used } = schedule(ids)
  const span = Math.max(minutes, used)
  const y = (energy) => HEIGHT - (energy / 5) * (HEIGHT - 16)
  const words = items.map((i) => (i.kind === 'break' ? 'break' : `${i.dance.name} ${i.dance.energy}`)).join(', ')
  return (
    <figure className="curve">
      <svg viewBox={`0 0 ${span} ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label={`Puff out of 5 through the evening: ${words}`}>
        {items.map((item) =>
          item.kind === 'break' ? (
            <rect key="break" className="curve__break" x={item.from} y={y(0.35)} width={item.to - item.from} height={HEIGHT - y(0.35)} />
          ) : (
            <rect
              key={item.dance.id}
              className={`curve__dance curve__dance--${item.dance.energy}`}
              x={item.from}
              y={y(item.dance.energy)}
              width={item.to - item.from}
              height={HEIGHT - y(item.dance.energy)}
            />
          ),
        )}
        {used > minutes && <line className="curve__end" x1={minutes} x2={minutes} y1="0" y2={HEIGHT} />}
      </svg>
      <figcaption>
        <span>{clock(0)}</span>
        <span>{clock(span)}</span>
      </figcaption>
    </figure>
  )
}
