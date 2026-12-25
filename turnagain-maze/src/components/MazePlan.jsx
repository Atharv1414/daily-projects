import { useMemo } from 'react'
import { CENTRE, ENTRANCE, MOUND, OUTER, RADIUS, boundary, cellShape, cellsOf, pointOf, routeLine } from '../maze/geometry.js'
import { GATES, HEDGES } from '../maze/planting.js'

const EDGE = RADIUS + 0.55
const join = (names) => names.map(boundary).join('')
const ALL_HEDGES = join(HEDGES)
const OUTSIDE = OUTER.map((piece) => piece.d).join('')

/**
 * The maze from above. With `seen`, only the ground in that set is drawn, with the hedges around it.
 * `routes` are lines laid on top; `at` is where the visitor stands.
 */
export default function MazePlan({ maze, label, seen, routes = [], at, small = false, onPick, className = '' }) {
  const drawn = useMemo(() => {
    const near = (name) => !seen || cellsOf(name).some((cell) => seen.has(cell))
    return {
      hedges: seen ? join(HEDGES.filter(near)) : ALL_HEDGES,
      outside: seen ? OUTER.filter((piece) => seen.has(piece.cell)).map((piece) => piece.d).join('') : OUTSIDE,
      shut: join(GATES.filter((name) => maze.shut.has(name) && near(name))),
      open: join(GATES.filter((name) => !maze.shut.has(name) && near(name))),
      ground: seen ? [...seen].map(cellShape).join('') : null,
    }
  }, [maze, seen])
  const mound = !seen || seen.has(CENTRE)
  const [ex, ey] = pointOf(ENTRANCE)

  return (
    <svg className={`plan ${small ? 'plan--small' : ''} ${className}`} viewBox={`${-EDGE} ${-EDGE} ${EDGE * 2} ${EDGE * 2}`} {...(label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true })}>
      {drawn.ground ? <path className="plan__ground" d={drawn.ground} /> : <circle className="plan__ground" r={RADIUS} />}
      {mound && <circle className="plan__mound" r={MOUND - 0.35} />}
      {mound && <circle className="plan__mound-top" r={(MOUND - 0.35) / 2} />}
      <path className="plan__hedge" d={drawn.hedges + drawn.outside} />
      {!small && <path className="plan__gate plan__gate--open" d={drawn.open} />}
      <path className="plan__gate plan__gate--shut" d={drawn.shut} />
      {routes.map((route) => (
        <path key={route.name} className={`plan__route plan__route--${route.name}`} d={routeLine(route.cells)} pathLength={route.drawn ? 1 : undefined} />
      ))}
      {!small && !at && <path className="plan__way-in" d={`M${ex - 0.45} ${RADIUS + 0.5}h0.9l-0.45 -0.55z`} />}
      {onPick && at !== undefined &&
        maze.ways[at].map((cell) => (
          <path key={cell} className="plan__pick" d={cellShape(cell)} onClick={() => onPick(cell)} />
        ))}
      {at !== undefined && <circle className="plan__walker" cx={pointOf(at)[0]} cy={pointOf(at)[1]} r={0.3} />}
      {!small && at !== undefined && !seen && at !== ENTRANCE && <circle className="plan__start" cx={ex} cy={ey} r={0.14} />}
    </svg>
  )
}
