import { useId, useRef } from 'react'
import { BACK, HOG, RADIUS, RELEASE, RINGS, SIDE } from '../ice/stones.js'

const VIEWS = {
  house: [HOG - 0.45, BACK + 0.45],
  whole: [RELEASE - 1.2, BACK + 0.45],
}

/** Speckled like the granite, with a handle that turns. Red has a straight handle and yellow a ring, so colour is not the only clue. */
function Stone({ stone, time = 0, size = 1 }) {
  const angle = stone.spin * time * 46
  return (
    <g transform={`translate(${stone.x} ${stone.y}) scale(${size})`} className={`stone stone--${stone.side}`}>
      <ellipse className="stone__shade" cx={0.03} cy={0.045} rx={RADIUS} ry={RADIUS} />
      <circle className="stone__rock" r={RADIUS} />
      <circle className="stone__cap" r={RADIUS * 0.66} />
      <g transform={`rotate(${angle})`}>
        {stone.side === 'red'
          ? <rect className="stone__grip" x={-0.022} y={-0.075} width={0.044} height={0.15} rx={0.02} />
          : <circle className="stone__grip stone__grip--ring" r={0.045} />}
      </g>
    </g>
  )
}

/**
 * The ice from above, with stones travelling left to right. `onAim` makes the sheet a place to put the broom by pointing;
 * the slider beside it does the same job from the keyboard.
 */
export default function Sheet({ view = 'house', stones, time, broom = null, path = null, sweeping = false, onAim, label, size = 1, className = '' }) {
  const [x0, x1] = VIEWS[view]
  const dots = useId()
  const svg = useRef(null)
  const aim = (event) => {
    if (!onAim || (event.type === 'pointermove' && event.buttons !== 1)) return
    const box = svg.current.getBoundingClientRect()
    const y = ((event.clientY - box.top) / box.height - 0.5) * 2 * SIDE
    onAim(Math.round(Math.min(2.2, Math.max(-2.2, y)) * 20) / 20)
  }
  const lead = stones.find((s) => s.id === 'thrown' && !s.out)
  return (
    <svg
      ref={svg}
      className={`sheet sheet--${view} ${onAim ? 'sheet--aim' : ''} ${className}`}
      viewBox={`${x0} ${-SIDE} ${x1 - x0} ${2 * SIDE}`}
      role="img"
      aria-label={label}
      onPointerDown={aim}
      onPointerMove={aim}
    >
      <defs>
        <pattern id={dots} width=".23" height=".19" patternUnits="userSpaceOnUse">
          <circle className="sheet__pebble" cx=".05" cy=".05" r=".016" />
          <circle className="sheet__pebble" cx=".16" cy=".13" r=".012" />
        </pattern>
      </defs>
      <rect className="sheet__ice" x={x0} y={-SIDE} width={x1 - x0} height={2 * SIDE} />
      {view === 'house' && <rect x={x0} y={-SIDE} width={x1 - x0} height={2 * SIDE} fill={`url(#${dots})`} />}
      {RINGS.map((r, i) => <circle key={r} className={`sheet__ring sheet__ring--${i}`} r={r} />)}
      <path className="sheet__line" d={`M${x0} 0H${x1}M0 ${-SIDE}V${SIDE}M${BACK} ${-SIDE}V${SIDE}`} />
      <path className="sheet__hog" d={`M${HOG} ${-SIDE}V${SIDE}${view === 'whole' ? `M${RELEASE} ${-SIDE}V${SIDE}` : ''}`} />
      {path && <polyline className="sheet__path" points={path.map(([x, y]) => `${x.toFixed(3)},${y.toFixed(3)}`).join(' ')} />}
      {broom !== null && (
        <g className="sheet__broom">
          <path className="sheet__aim" d={`M${RELEASE} 0L0 ${broom}`} />
          <path className="sheet__brush" d={`M-.2 ${broom}H.2M0 ${broom - 0.2}V${broom + 0.2}`} />
        </g>
      )}
      {stones.filter((s) => !s.out).map((s) => <Stone key={s.id} stone={s} time={s.id === 'thrown' ? time : 0} size={size} />)}
      {sweeping && lead && (
        <path className="sheet__sweepers" d={`M${lead.x + 0.26} ${lead.y - 0.2}l.1 .14M${lead.x + 0.4} ${lead.y + 0.2}l.1 -.14`} />
      )}
    </svg>
  )
}
