import { km } from '../lib/format.js'

const W = 640
const H = 170
const PAD = { left: 44, right: 12, top: 14, bottom: 30 }

/** Elevation along the courier route, with the van route's profile dashed behind it. */
export default function ElevationProfile({ route, shortest }) {
  if (!route) return null
  const routes = [route, shortest].filter(Boolean)
  const maxD = Math.max(...routes.map((r) => r.distance_m))
  const maxE = Math.max(140, ...routes.flatMap((r) => r.profile.map((p) => p[1])))
  const x = (d) => PAD.left + (d / maxD) * (W - PAD.left - PAD.right)
  const y = (e) => H - PAD.bottom - (e / maxE) * (H - PAD.top - PAD.bottom)
  const line = (r) => r.profile.map(([d, e], i) => `${i ? 'L' : 'M'}${x(d).toFixed(1)} ${y(e).toFixed(1)}`).join(' ')
  const area = `${line(route)} L${x(route.distance_m)} ${y(0)} L${x(0)} ${y(0)} Z`
  const differs = shortest && shortest.places.join() !== route.places.join()
  const ticks = [0, 40, 80, 120].filter((t) => t <= maxE)
  const summary = `Elevation profile: ${km(route.distance_m)} with ${route.climb_m} m of climbing${
    differs ? `; the shortest route is ${km(shortest.distance_m)} with ${shortest.climb_m} m of climbing` : ''
  }.`
  return (
    <figure className="profile">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={summary}>
        {ticks.map((t) => (
          <g key={t} className="profile__grid">
            <line x1={PAD.left} x2={W - PAD.right} y1={y(t)} y2={y(t)} />
            <text x={PAD.left - 8} y={y(t) + 4} textAnchor="end">
              {t} m
            </text>
          </g>
        ))}
        <path className="profile__area" d={area} />
        {differs && <path className="profile__shortest" d={line(shortest)} />}
        <path className="profile__line" d={line(route)} />
        <text className="profile__axis" x={W - PAD.right} y={H - 8} textAnchor="end">
          {km(maxD)}
        </text>
        <text className="profile__axis" x={PAD.left} y={H - 8}>
          0 km
        </text>
      </svg>
      <figcaption>
        <span className="key key--route">Our route</span>
        {differs && <span className="key key--shortest">Shortest route (what a van would take)</span>}
      </figcaption>
    </figure>
  )
}
