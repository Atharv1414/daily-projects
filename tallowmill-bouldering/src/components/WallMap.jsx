import { CIRCUITS, SECTIONS, circuitById, sectionById } from '../lib/wall.js'

const HEIGHT = 520
const FLOOR = 490

/** How dark a panel is drawn: steeper walls sit in more shadow. */
const shade = (angle) => Math.min(0.42, Math.max(0, (angle - 80) / 140))

/**
 * The wall as seen from the mats, with every hold on the current filter. Choosing a problem dims
 * the rest and numbers its holds in climbing order, with tape marks on the starts and the top.
 * The drawing is a picture: the list beside it is how keyboard and screen-reader users choose.
 */
export default function WallMap({ problems, selected, onSelect }) {
  const chosen = problems.find((p) => p.id === selected) ?? null
  const label = chosen
    ? `Wall map showing ${chosen.id} ${chosen.name}, a ${circuitById(chosen.circuit).name.toLowerCase()} problem on ${sectionById(chosen.section).name}, ${chosen.holds.length} holds.`
    : `Wall map showing ${problems.length} problems across ${SECTIONS.length} sections.`

  return (
    <svg className="wallmap" viewBox={`0 0 1200 ${HEIGHT}`} role="img" aria-label={label}>
      <defs>
        <pattern id="tnuts" width="24" height="24" patternUnits="userSpaceOnUse">
          <circle cx="12" cy="12" r="1.6" className="wallmap__tnut" />
        </pattern>
      </defs>
      {SECTIONS.map((s) => (
        <g key={s.id}>
          <rect x={s.x0} y="34" width={s.x1 - s.x0} height={FLOOR - 34} rx="6" className="wallmap__panel" />
          <rect x={s.x0} y="34" width={s.x1 - s.x0} height={FLOOR - 34} rx="6" fill="url(#tnuts)" />
          <rect x={s.x0} y="34" width={s.x1 - s.x0} height={FLOOR - 34} rx="6" className="wallmap__shadow" style={{ opacity: shade(s.angle) }} />
          <text x={(s.x0 + s.x1) / 2} y="22" textAnchor="middle" className="wallmap__label">
            {s.name} · {s.angle}°
          </text>
        </g>
      ))}
      <rect x="0" y={FLOOR} width="1200" height={HEIGHT - FLOOR} className="wallmap__mats" />

      {problems.map((p) => {
        const circuit = circuitById(p.circuit)
        const active = chosen?.id === p.id
        return (
          <g
            key={p.id}
            className={`wallmap__problem ${chosen ? (active ? 'is-active' : 'is-dimmed') : ''}`}
            onClick={() => onSelect?.(p.id)}
            data-problem={p.id}
          >
            {active && <polyline className="wallmap__beta" points={p.holds.map((h) => `${h.x},${h.y}`).join(' ')} />}
            {p.holds.map((h, i) => (
              <g key={i} transform={`translate(${h.x} ${h.y}) rotate(${h.turn})`}>
                <ellipse rx={h.r} ry={h.r * 0.68} fill={circuit.colour} className="wallmap__hold" />
                <circle r="1.8" className="wallmap__bolt" />
              </g>
            ))}
            {active &&
              p.holds.map((h, i) => {
                const start = i < p.starts
                const top = i === p.holds.length - 1
                return (
                  <g key={`n${i}`} transform={`translate(${h.x + h.r + 4} ${h.y - h.r - 2})`} className="wallmap__tag">
                    <rect x="-2" y="-13" width={start || top ? 22 : 18} height="17" rx="3" />
                    <text x={start || top ? 9 : 7} y="0" textAnchor="middle">
                      {start ? 'S' : top ? 'T' : i + 1 - p.starts}
                    </text>
                  </g>
                )
              })}
          </g>
        )
      })}
      <g className="wallmap__legend" aria-hidden="true">
        {CIRCUITS.map((c, i) => (
          <g key={c.id} transform={`translate(${30 + i * 110} ${HEIGHT - 12})`}>
            <circle r="6" fill={c.colour} className="wallmap__hold" />
            <text x="12" y="4">
              {c.name}
            </text>
          </g>
        ))}
      </g>
    </svg>
  )
}
