/** The classic climber's grade pyramid: sends per grade, hardest at the top, flashes shaded darker. */
export default function GradePyramid({ rows }) {
  const used = rows.filter((r) => r.sends > 0)
  if (used.length === 0) return null
  const first = rows.findIndex((r) => r.sends > 0)
  const shown = rows.slice(first)
  const max = Math.max(...shown.map((r) => r.sends))
  const rowH = 30
  const w = 560
  const mid = w / 2 + 30
  const half = (w - 120) / 2
  return (
    <figure className="pyramid">
      <svg viewBox={`0 0 ${w + 40} ${shown.length * rowH + 10}`} role="img" aria-labelledby="pyramid-caption">
        {shown.map((r, i) => {
          const len = (r.sends / max) * half
          const flash = (r.flashes / max) * half
          const y = i * rowH + 4
          return (
            <g key={r.grade}>
              <text x="40" y={y + 18} className="pyramid__grade" textAnchor="end">
                {r.grade}
              </text>
              {r.sends > 0 && <rect x={mid - len} y={y} width={len * 2} height={rowH - 8} rx="4" className="pyramid__bar" />}
              {r.flashes > 0 && <rect x={mid - flash} y={y} width={flash * 2} height={rowH - 8} rx="4" className="pyramid__flash" />}
              <text x={w + 30} y={y + 18} className="pyramid__count" textAnchor="end">
                {r.sends}
              </text>
            </g>
          )
        })}
      </svg>
      <figcaption id="pyramid-caption">
        Sends per grade, hardest at the top. The darker centre is flashes. {used.map((r) => `${r.grade}: ${r.sends}`).join(', ')}.
      </figcaption>
    </figure>
  )
}
