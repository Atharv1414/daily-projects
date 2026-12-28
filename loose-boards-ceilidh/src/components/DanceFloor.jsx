import { useCallback, useMemo, useRef } from 'react'
import { degrees, drawing, footprint, perform, positionsAt } from '../dance/perform.js'

/** One person from above: shoulders, head, nose. Robins have a round skirt or kilt, so colour is not the only clue. */
function Dancer({ id, followed, groupRef }) {
  const robin = id[0] === 'R'
  return (
    <g ref={groupRef} className={`dancer dancer--${robin ? 'robin' : 'lark'}${followed ? ' dancer--you' : ''}`}>
      {followed && <circle className="dancer__ring" r="0.42" />}
      {robin && <circle className="dancer__skirt" r="0.27" />}
      <ellipse className="dancer__body" rx="0.13" ry="0.25" />
      <circle className="dancer__head" cx="0.02" r="0.12" />
      <path className="dancer__nose" d="M0.12 -0.05 L0.2 0 L0.12 0.05Z" />
    </g>
  )
}

/**
 * The hall floor from above. `useDraw` returns a function that moves the dancers directly, so sixty
 * frames a second never go through React.
 */
export function useDancers(dance) {
  const performance = useMemo(() => perform(dance), [dance])
  const groups = useRef({})
  const draw = useCallback(
    (bar) => {
      const now = positionsAt(performance, bar)
      for (const id of performance.ids) {
        const { x, y, f } = now[id]
        groups.current[id]?.setAttribute('transform', `translate(${x.toFixed(3)} ${y.toFixed(3)}) rotate(${degrees(f).toFixed(1)})`)
      }
    },
    [performance],
  )
  return { performance, groups, draw }
}

export default function DanceFloor({ dance, dancers, trails = 'none', follow = null, label }) {
  const { performance, groups } = dancers
  const box = footprint(dance, 0.7)
  return (
    <svg className="floor" viewBox={`${box.x} ${box.y} ${box.width} ${box.height}`} role="img" aria-label={label}>
      <g className="trails" aria-hidden="true">
        {drawing(dance)
          .filter(({ id }) => trails === 'all' || id === follow)
          .map(({ id, d }) => (
            <path key={id} d={d} className={`trail trail--${id[0] === 'R' ? 'robin' : 'lark'}${id === follow ? ' trail--you' : ''}`} />
          ))}
      </g>
      <g aria-hidden="true">
        {performance.ids.map((id) => (
          <Dancer
            key={id}
            id={id}
            followed={id === follow}
            groupRef={(node) => {
              groups.current[id] = node
            }}
          />
        ))}
      </g>
    </svg>
  )
}

/** The dance as a drawing: every path anybody walks, all at once. */
export function Emblem({ dance, className = '' }) {
  const box = footprint(dance, 0.25)
  const side = Math.max(box.width, box.height)
  const x = box.x - (side - box.width) / 2
  const y = box.y - (side - box.height) / 2
  return (
    <svg className={`emblem ${className}`} viewBox={`${x} ${y} ${side} ${side}`} aria-hidden="true">
      {drawing(dance).map(({ id, d }) => (
        <path key={id} d={d} pathLength="1" className={`trail trail--${id[0] === 'R' ? 'robin' : 'lark'}`} />
      ))}
    </svg>
  )
}
