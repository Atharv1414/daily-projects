import { shortDate } from '../lib/format.js'

/** Weekly running total of pledges for one area, against its take-up threshold. */
export default function TimelineChart({ weeks, series, threshold, name }) {
  const W = 640
  const H = 220
  const pad = { l: 44, r: 16, t: 16, b: 32 }
  const top = Math.max(threshold, ...series) * 1.12
  const x = (i) => pad.l + (i / Math.max(1, weeks.length - 1)) * (W - pad.l - pad.r)
  const y = (v) => H - pad.b - (v / top) * (H - pad.t - pad.b)
  const line = series.map((v, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(v).toFixed(1)}`).join(' ')
  const ticks = [0, Math.round(top / 2), Math.round(top)]
  const last = series[series.length - 1] ?? 0
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${name}: ${last} pledges by ${shortDate(weeks[weeks.length - 1])}, threshold ${threshold}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} className="chart__grid" />
            <text x={pad.l - 8} y={y(t) + 4} textAnchor="end" className="chart__tick">
              {t}
            </text>
          </g>
        ))}
        <line x1={pad.l} x2={W - pad.r} y1={y(threshold)} y2={y(threshold)} className="chart__threshold" />
        <text x={W - pad.r} y={y(threshold) - 6} textAnchor="end" className="chart__threshold-label">
          35% threshold ({threshold})
        </text>
        <path d={`${line} L${x(series.length - 1)} ${y(0)} L${x(0)} ${y(0)} Z`} className="chart__area" />
        <path d={line} className="chart__line" />
        {[0, Math.floor((weeks.length - 1) / 2), weeks.length - 1].map((i) => (
          <text key={i} x={x(i)} y={H - 10} textAnchor="middle" className="chart__tick">
            {shortDate(weeks[i])}
          </text>
        ))}
      </svg>
    </figure>
  )
}
