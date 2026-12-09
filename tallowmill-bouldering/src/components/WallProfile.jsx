import { CIRCUITS, SECTIONS } from '../lib/wall.js'

/**
 * The hero drawing: the wall cut through from the side, so the angles read at a glance.
 * Each section's outline leans by its real angle from the floor.
 */
export default function WallProfile() {
  const floor = 300
  const height = 240
  const starts = [80, 230, 370, 470]
  return (
    <svg className="profile" viewBox="0 0 820 330" role="img" aria-label="Side view of the four wall sections: the slab at 80 degrees, the wave at 100, the prow at 115 and the cave at 135.">
      <line x1="0" y1={floor} x2="820" y2={floor} className="profile__floor" />
      {[...SECTIONS]
        .sort((a, b) => a.angle - b.angle)
        .map((s, i) => {
          const x = starts[i]
          const lean = height / Math.tan((s.angle * Math.PI) / 180)
          const topX = x - lean
          return (
            <g key={s.id} className="profile__section">
              <path d={`M ${x} ${floor} L ${topX} ${floor - height} L ${topX + 26} ${floor - height}`} className="profile__line" />
              {[0.28, 0.55, 0.8].map((f, k) => (
                <ellipse key={f} cx={x + (topX - x) * f + (k % 2 ? 9 : -9)} cy={floor - height * f} rx="8" ry="5.5" fill={CIRCUITS[(i + k * 2) % CIRCUITS.length].colour} className="profile__hold" />
              ))}
              <text x={topX + 34} y={floor - height + 6} className="profile__angle">
                {s.angle}°
              </text>
              <text x={x - 8} y={floor + 26} className="profile__name">
                {s.name.replace('The ', '')}
              </text>
            </g>
          )
        })}
      <rect x="0" y={floor} width="820" height="14" className="profile__mats" />
    </svg>
  )
}
