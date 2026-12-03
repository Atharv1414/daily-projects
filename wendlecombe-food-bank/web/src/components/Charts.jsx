import { formatNumber, formatShortDate } from '../lib/format.js'

/**
 * Vertical bars with a value label on each, drawn in SVG so they scale with the page.
 * `series` is [{ key, label, className }]; stacked when there is more than one.
 */
export function WeeklyBars({ rows, series, title, unit = '' }) {
  const width = 640
  const height = 260
  const pad = { top: 24, right: 8, bottom: 40, left: 8 }
  const totals = rows.map((r) => series.reduce((sum, s) => sum + r[s.key], 0))
  const max = Math.max(1, ...totals)
  const band = (width - pad.left - pad.right) / rows.length
  const barWidth = band * 0.66
  const scale = (v) => (v / max) * (height - pad.top - pad.bottom)
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title}>
        <line x1={pad.left} x2={width - pad.right} y1={height - pad.bottom} y2={height - pad.bottom} className="chart__axis" />
        {rows.map((r, i) => {
          const x = pad.left + i * band + (band - barWidth) / 2
          let y = height - pad.bottom
          return (
            <g key={r.week_start}>
              {series.map((s) => {
                const h = scale(r[s.key])
                y -= h
                return <rect key={s.key} x={x} y={y} width={barWidth} height={h} className={s.className} />
              })}
              <text x={x + barWidth / 2} y={y - 6} className="chart__value" textAnchor="middle">
                {formatNumber(totals[i])}
              </text>
              {i % 2 === 0 && (
                <text x={x + barWidth / 2} y={height - pad.bottom + 18} className="chart__tick" textAnchor="middle">
                  {formatShortDate(r.week_start)}
                </text>
              )}
            </g>
          )
        })}
      </svg>
      <figcaption>
        {series.length > 1 && (
          <span className="legend">
            {series.map((s) => (
              <span key={s.key} className="legend__item">
                <span className={`legend__swatch ${s.className}`} aria-hidden="true" />
                {s.label}
              </span>
            ))}
          </span>
        )}
        <span className="chart__unit">{unit}</span>
      </figcaption>
    </figure>
  )
}

export function ShareBars({ sources }) {
  return (
    <ul className="shares">
      {sources.map((s) => (
        <li key={s.source} className="shares__row">
          <span className="shares__label">{s.source}</span>
          <span className="shares__track" aria-hidden="true">
            <span className="shares__fill" style={{ inlineSize: `${Math.max(1, s.share * 100)}%` }} />
          </span>
          <span className="shares__value">
            {formatNumber(s.kilograms)} kg ({Math.round(s.share * 100)}%)
          </span>
        </li>
      ))}
    </ul>
  )
}
