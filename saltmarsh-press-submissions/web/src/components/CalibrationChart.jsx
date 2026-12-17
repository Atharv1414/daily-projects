import { signed } from '../lib/format.js'

/**
 * Each reader on one line from harsh to generous: a hollow mark for the raw estimate and a
 * solid one for the shrunk value the desk actually uses. A table with the same numbers sits
 * under it for anyone who prefers figures.
 */
export default function CalibrationChart({ readers, range = 4 }) {
  const w = 560
  const left = 170
  const right = 24
  const row = 34
  const h = readers.length * row + 40
  const x = (v) => left + ((Math.max(-range, Math.min(range, v)) + range) / (2 * range)) * (w - left - right)
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${w} ${h}`} className="chart__svg" role="img" aria-labelledby="chart-title">
        <title id="chart-title">How harsh or generous each reader scores, in points out of 20</title>
        {[-4, -2, 0, 2, 4].map((v) => (
          <g key={v}>
            <line className={v === 0 ? 'chart__zero' : 'chart__grid'} x1={x(v)} x2={x(v)} y1="10" y2={h - 26} />
            <text className="chart__axis" x={x(v)} y={h - 8} textAnchor="middle">
              {signed(v, 0)}
            </text>
          </g>
        ))}
        {readers.map((r, i) => {
          const y = 26 + i * row
          return (
            <g key={r.id}>
              <text className="chart__name" x={left - 12} y={y + 4} textAnchor="end">
                {r.name}
              </text>
              <line className="chart__span" x1={x(r.raw_leniency)} x2={x(r.leniency)} y1={y} y2={y} />
              <circle className="chart__raw" cx={x(r.raw_leniency)} cy={y} r="6" />
              <circle className={r.leniency < 0 ? 'chart__dot chart__dot--harsh' : 'chart__dot'} cx={x(r.leniency)} cy={y} r="6" />
            </g>
          )
        })}
      </svg>
      <figcaption className="chart__caption">
        <span className="chart__key chart__key--raw">raw estimate</span>
        <span className="chart__key chart__key--used">used by the desk (shrunk for readers with few shared reads)</span>
      </figcaption>
    </figure>
  )
}
