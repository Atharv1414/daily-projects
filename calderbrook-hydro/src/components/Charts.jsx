import { SCHEME, formatMonth } from '../lib/hydro.js'
import { CATEGORIES } from '../lib/fund.js'
import { gbp } from '../lib/shares.js'

const LOG_MIN = Math.log(0.2)
const LOG_MAX = Math.log(25)

/** Flow-duration curve on a log flow axis, with the band the screw can use and the chosen flow marked. */
export function DurationChart({ curve, flow, exceeded }) {
  const W = 560
  const H = 280
  const pad = { l: 52, r: 14, t: 14, b: 40 }
  const x = (p) => pad.l + p * (W - pad.l - pad.r)
  const y = (q) => pad.t + (1 - (Math.log(Math.max(0.2, Math.min(25, q))) - LOG_MIN) / (LOG_MAX - LOG_MIN)) * (H - pad.t - pad.b)
  const start = SCHEME.handsOff + SCHEME.fishPass + SCHEME.startFlow
  const full = SCHEME.handsOff + SCHEME.fishPass + SCHEME.designFlow
  const line = curve.map((pt, i) => `${i ? 'L' : 'M'}${x(pt.p).toFixed(1)} ${y(pt.q).toFixed(1)}`).join(' ')
  const ticks = [0.2, 0.5, 1, 2, 5, 10, 20]

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Flow-duration curve. A flow of ${flow.toFixed(2)} cubic metres per second or more happened on ${Math.round(exceeded * 100)}% of days.`}>
        <rect className="chart__band" x={pad.l} y={y(full)} width={W - pad.l - pad.r} height={y(start) - y(full)} />
        <text className="chart__band-label" x={W - pad.r - 6} y={y(full) + 14} textAnchor="end">screw turning</text>
        {ticks.map((t) => (
          <g key={t}>
            <line className="chart__grid" x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} />
            <text className="chart__tick" x={pad.l - 8} y={y(t) + 4} textAnchor="end">{t}</text>
          </g>
        ))}
        {[0, 0.25, 0.5, 0.75, 1].map((p) => (
          <text key={p} className="chart__tick" x={x(p)} y={H - pad.b + 18} textAnchor="middle">{Math.round(p * 100)}%</text>
        ))}
        <text className="chart__axis" x={pad.l} y={H - 4}>Share of days the flow was at least this high</text>
        <text className="chart__axis" transform={`translate(12 ${pad.t + 120}) rotate(-90)`} textAnchor="middle">m³/s (log)</text>
        <path className="chart__line" d={line} />
        <line className="chart__marker" x1={x(exceeded)} x2={x(exceeded)} y1={pad.t} y2={H - pad.b} />
        <circle className="chart__dot" cx={x(exceeded)} cy={y(flow)} r="6" />
      </svg>
    </figure>
  )
}

/** Generation by month for the hydrological year, the selected month picked out. */
export function MonthBars({ months, selected }) {
  const W = 560
  const H = 220
  const pad = { l: 40, r: 8, t: 18, b: 30 }
  const max = Math.max(...months.map((m) => m.mwh), 1)
  const bw = (W - pad.l - pad.r) / months.length
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Generation by month: ${months.map((m) => `${formatMonth(m.month)} ${m.mwh.toFixed(1)} megawatt hours`).join(', ')}.`}>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line className="chart__grid" x1={pad.l} x2={W - pad.r} y1={pad.t + (1 - f) * (H - pad.t - pad.b)} y2={pad.t + (1 - f) * (H - pad.t - pad.b)} />
            <text className="chart__tick" x={pad.l - 6} y={pad.t + (1 - f) * (H - pad.t - pad.b) + 4} textAnchor="end">{Math.round(max * f)}</text>
          </g>
        ))}
        {months.map((m, i) => {
          const h = (m.mwh / max) * (H - pad.t - pad.b)
          return (
            <g key={m.month}>
              <rect className={`chart__bar ${m.month === selected ? 'chart__bar--on' : ''}`} x={pad.l + i * bw + 4} y={H - pad.b - h} width={bw - 8} height={h} rx="2" />
              <text className="chart__tick" x={pad.l + i * bw + bw / 2} y={H - pad.b + 16} textAnchor="middle">{formatMonth(m.month)}</text>
            </g>
          )
        })}
        <text className="chart__axis" x={pad.l} y={12}>MWh</text>
      </svg>
    </figure>
  )
}

/** Grants by year, stacked by category. */
export function FundBars({ rows }) {
  const W = 560
  const H = 240
  const pad = { l: 56, r: 8, t: 12, b: 30 }
  const max = Math.max(...rows.map((r) => r.total), 1)
  const bw = (W - pad.l - pad.r) / rows.length
  const keys = Object.keys(CATEGORIES)
  const scale = (v) => (v / max) * (H - pad.t - pad.b)
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Grants by year: ${rows.map((r) => `${r.year} ${gbp(r.total)}`).join(', ')}.`}>
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line className="chart__grid" x1={pad.l} x2={W - pad.r} y1={pad.t + (1 - f) * (H - pad.t - pad.b)} y2={pad.t + (1 - f) * (H - pad.t - pad.b)} />
            <text className="chart__tick" x={pad.l - 6} y={pad.t + (1 - f) * (H - pad.t - pad.b) + 4} textAnchor="end">{gbp(max * f)}</text>
          </g>
        ))}
        {rows.map((r, i) => {
          let top = H - pad.b
          return (
            <g key={r.year}>
              {keys.map((k) => {
                const h = scale(r[k])
                top -= h
                return h > 0 ? <rect key={k} className={`chart__stack chart__stack--${k}`} x={pad.l + i * bw + 6} y={top} width={bw - 12} height={h} /> : null
              })}
              <text className="chart__tick" x={pad.l + i * bw + bw / 2} y={H - pad.b + 16} textAnchor="middle">{r.year}</text>
            </g>
          )
        })}
      </svg>
      <figcaption>
        <ul className="legend">
          {keys.map((k) => <li key={k}><span className={`legend__swatch chart__stack--${k}`} aria-hidden="true" />{CATEGORIES[k]}</li>)}
        </ul>
      </figcaption>
    </figure>
  )
}
