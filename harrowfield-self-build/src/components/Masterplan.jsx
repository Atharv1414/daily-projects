import { add, bearing, scale } from '../lib/geometry.js'
import { PLOTS } from '../data/plots.js'
import { STATUS_LABEL } from '../data/site.js'
import { formatGbp } from '../lib/costs.js'

const GAP = 2.5
const LANE_EDGE = 7

/** Plot outlines in site metres, laid out along the lane from west to east. */
export function plotShapes(plots = PLOTS) {
  const cursor = { north: 0, south: 2 }
  return plots.map((p) => {
    const x = cursor[p.side] + p.width / 2
    cursor[p.side] += p.width + GAP
    const front = { x, y: p.side === 'north' ? LANE_EDGE : -LANE_EDGE }
    const across = bearing(p.gardenBearing + 90)
    const back = bearing(p.gardenBearing)
    const corner = (u, v) => add(front, add(scale(across, u), scale(back, v)))
    const poly = [corner(-p.width / 2, 0), corner(p.width / 2, 0), corner(p.width / 2, p.depth), corner(-p.width / 2, p.depth)]
    const label = corner(0, Math.min(12, p.depth / 3))
    return { plot: p, poly, label }
  })
}

const pts = (poly) => poly.map((q) => `${q.x.toFixed(1)},${(-q.y).toFixed(1)}`).join(' ')

/**
 * The site plan, drawn in metres with north up. Plots are buttons: click or press Enter to open one. Sold and
 * reserved plots are hatched so status never relies on colour alone.
 */
export function Masterplan({ selected, visible, onSelect, compact = false }) {
  const shapes = plotShapes()
  return (
    <figure className={`masterplan${compact ? ' masterplan--compact' : ''}`}>
      <svg viewBox="-42 -58 226 116" role="group" aria-label="Site plan of Harrowfield Lane with 14 plots">
        <defs>
          <pattern id="hatch" width="2.4" height="2.4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="2.4" className="masterplan__hatchline" />
          </pattern>
          <pattern id="dots" width="3" height="3" patternUnits="userSpaceOnUse">
            <circle cx="1.5" cy="1.5" r="0.5" className="masterplan__dot" />
          </pattern>
        </defs>
        <rect x="-42" y="-58" width="226" height="116" className="masterplan__field" />
        <path d="M-42 -3 C 20 -5, 90 -6, 184 -1 L 184 7 C 90 2, 20 3, -42 5 Z" className="masterplan__lane" />
        <path d="M-42 1 C 20 -1, 90 -2, 184 3" className="masterplan__centreline" />
        <rect x="-36" y="-50" width="30" height="40" className="masterplan__orchard" />
        <text x="-21" y="-28" className="masterplan__note">ORCHARD</text>
        <rect x="-34" y="10" width="26" height="16" className="masterplan__workshop" />
        <text x="-21" y="20" className="masterplan__note">WORKSHOP</text>
        <ellipse cx="166" cy="36" rx="12" ry="8" className="masterplan__pond" />
        <text x="166" y="37.5" className="masterplan__note">SuDS POND</text>
        <path d="M162 -58 C 164 -40, 172 -30, 184 -24" className="masterplan__brook" />
        <g className="masterplan__north" transform="translate(174 -48)">
          <path d="M0 -6 L3 4 L0 2 L-3 4 Z" />
          <text y="11">N</text>
        </g>
        <g className="masterplan__scale" transform="translate(-36 50)">
          <path d="M0 0h20M0 -1.5v3M10 -1v2M20 -1.5v3" />
          <text x="10" y="-3">20 m</text>
        </g>
        {shapes.map(({ plot, poly, label }) => {
          const hidden = visible && !visible.has(plot.id)
          const name = `Plot ${plot.id}, ${STATUS_LABEL[plot.status]}, ${plot.side}-facing garden, ${formatGbp(plot.price)}`
          return (
            <g
              key={plot.id}
              className={`plot plot--${plot.status}${selected === plot.id ? ' is-selected' : ''}${hidden ? ' is-dimmed' : ''}`}
              role="button"
              tabIndex={hidden ? -1 : 0}
              aria-label={name}
              aria-pressed={selected === plot.id}
              onClick={() => onSelect?.(plot.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  onSelect?.(plot.id)
                }
              }}
            >
              <polygon points={pts(poly)} className="plot__shape" />
              {plot.status !== 'available' && <polygon points={pts(poly)} fill="url(#hatch)" className="plot__hatch" />}
              <text x={label.x} y={-label.y} className="plot__label">{plot.id}</text>
            </g>
          )
        })}
      </svg>
      {!compact && (
        <figcaption className="legend mono">
          <span><i className="swatch swatch--available" /> Available</span>
          <span><i className="swatch swatch--reserved" /> Reserved</span>
          <span><i className="swatch swatch--sold" /> Sold</span>
          <span>Plots drawn to scale · north up</span>
        </figcaption>
      )}
    </figure>
  )
}
