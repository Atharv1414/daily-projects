import { useMemo } from 'react'
import { PLACE_BY_ID, PLACES, STREETS } from '../lib/kelderby.js'
import { contours } from '../lib/terrain.js'

// Which side of the dot each label sits, so names do not collide.
const LABEL = {
  quay: ['end', -12, -12],
  canal: ['start', -6, -14],
  mills: ['end', -12, -10],
  station: ['start', 12, 20],
  docks: ['start', 12, 22],
  market: ['start', 14, 4],
  castle: ['end', -12, -12],
  grange: ['start', 12, -12],
  uni: ['start', 10, -14],
  infirmary: ['start', 14, 22],
  brewery: ['start', 14, 20],
  retail: ['end', -14, -14],
  park: ['end', -12, -14],
  heights: ['end', -14, -16],
}

const CONTOURS = contours()

function pathFor(places) {
  return places.map((id, i) => `${i ? 'L' : 'M'}${PLACE_BY_ID[id].x} ${PLACE_BY_ID[id].y}`).join(' ')
}

/**
 * The hand-drawn street map. Optional `onPick` makes every place a keyboard-operable button.
 * `route` is the courier route (solid), `shortest` the van route it avoids (dashed).
 */
export default function CityMap({ route, shortest, pickup, dropoff, onPick, nextPick = 'pickup', title, compact = false }) {
  const routeKey = route?.places.join('-')
  const showShortest = shortest && shortest.places.join('-') !== routeKey
  const streets = useMemo(
    () =>
      STREETS.map((s) => {
        const a = PLACE_BY_ID[s.a]
        const b = PLACE_BY_ID[s.b]
        return { ...s, d: `M${a.x} ${a.y} L${b.x} ${b.y}`, mx: (a.x + b.x) / 2, my: (a.y + b.y) / 2 }
      }),
    [],
  )
  return (
    <svg
      className={`city-map${compact ? ' city-map--compact' : ''}`}
      viewBox="0 0 1000 700"
      role="group"
      aria-label={title ?? 'Map of Kelderby with contour lines'}
    >
      <rect className="city-map__ground" width="1000" height="700" rx="18" />
      <path
        className="city-map__river"
        d="M0 610 C120 640 170 600 260 618 S420 680 540 650 S760 640 860 672 L1000 690 L1000 700 L0 700 Z"
      />
      <g className="city-map__contours" aria-hidden="true">
        {CONTOURS.map(({ level, segments }) => (
          <path
            key={level}
            className={level % 40 === 0 ? 'is-index' : undefined}
            d={segments.map(([x1, y1, x2, y2]) => `M${x1.toFixed(1)} ${y1.toFixed(1)}L${x2.toFixed(1)} ${y2.toFixed(1)}`).join('')}
          />
        ))}
      </g>
      <g className="city-map__streets" aria-hidden="true">
        {streets.map((s) => (
          <path key={s.name} d={s.d} className={`street street--${s.surface}`} />
        ))}
      </g>
      {showShortest && <path className="city-map__shortest" d={pathFor(shortest.places)} aria-hidden="true" />}
      {route && <path key={routeKey} className="city-map__route" d={pathFor(route.places)} pathLength="1" aria-hidden="true" />}
      <g className="city-map__places">
        {PLACES.map((p) => {
          const [anchor, dx, dy] = LABEL[p.id]
          const role = p.id === pickup ? 'pickup' : p.id === dropoff ? 'dropoff' : null
          // Accessible names start with the visible text (WCAG 2.5.3, label in name).
          const visible = `${p.name}${compact ? '' : ` ${p.elevation_m} m`}`
          const label = `${visible}${role ? `, current ${role === 'pickup' ? 'pickup (A)' : 'drop-off (B)'}` : ''}`
          const content = (
            <>
              <circle cx={p.x} cy={p.y} r={role ? 11 : 7} className={`place__dot${role ? ` place__dot--${role}` : ''}`} />
              <text x={p.x + dx} y={p.y + dy} textAnchor={anchor} className="place__name" aria-hidden="true">
                {p.name}
                {!compact && <tspan className="place__height"> {p.elevation_m} m</tspan>}
              </text>
            </>
          )
          if (!onPick) {
            return (
              <g key={p.id} className="place" role="img" aria-label={label}>
                {content}
              </g>
            )
          }
          return (
            <g
              key={p.id}
              className="place place--button"
              role="button"
              tabIndex={0}
              aria-label={`${label}. Set as ${nextPick === 'pickup' ? 'pickup' : 'drop-off'}`}
              onClick={() => onPick(p.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  onPick(p.id)
                }
              }}
            >
              <circle cx={p.x} cy={p.y} r="22" className="place__hit" />
              {content}
            </g>
          )
        })}
      </g>
      <g className="city-map__pins" aria-hidden="true">
        {[
          [pickup, 'A'],
          [dropoff, 'B'],
        ]
          .filter(([id]) => PLACE_BY_ID[id])
          .map(([id, letter]) => (
            <text key={letter} x={PLACE_BY_ID[id].x} y={PLACE_BY_ID[id].y + 4} textAnchor="middle" className="place__pin">
              {letter}
            </text>
          ))}
      </g>
    </svg>
  )
}
