import { Link } from '../lib/router.jsx'
import { percent, STATUS_LABEL } from '../lib/format.js'
import { RULES } from '../lib/businessCase.js'

const HEADEND = [372, 262]


/**
 * The town drawn as its eight cabinet areas, with a fibre strand from the headend to each.
 * A strand lights up in proportion to how close the area is to its take-up threshold.
 */
export default function TownMap({ areas, highlight, streets = [], compact = false }) {
  return (
    <figure className={`townmap${compact ? ' townmap--compact' : ''}`}>
      <svg viewBox="20 30 760 500" role="group" aria-labelledby="townmap-title">
        <title id="townmap-title">Map of Brindlecombe's eight build areas</title>
        <path className="townmap__river" d="M20 330 C120 300 160 380 260 360 S420 300 500 340 S700 470 780 440" />
        {areas.map((a) => {
          const lit = a.status === 'gathering' ? Math.min(1, a.take_up / RULES.take_up_threshold) : 1
          const [lx, ly] = a.label
          const length = Math.hypot(lx - HEADEND[0], ly - HEADEND[1])
          return (
            <g key={a.code} className={`townmap__area townmap__area--${a.status}${highlight === a.code ? ' is-current' : ''}`}>
              <Link to={`/areas/${a.code}`} aria-label={`${a.name}: ${STATUS_LABEL[a.status]}, ${percent(a.take_up)} pledged`}>
                <polygon points={a.shape} className="townmap__shape" style={{ '--take': Math.min(1, a.take_up / 0.6) }} />
                {!compact && (
                  <text x={lx} y={ly < HEADEND[1] ? ly - 14 : ly + 26} className="townmap__label" textAnchor="middle">
                    {a.name}
                  </text>
                )}
              </Link>
              <line
                x1={HEADEND[0]}
                y1={HEADEND[1]}
                x2={lx}
                y2={ly}
                className="townmap__strand-dim"
                aria-hidden="true"
              />
              <line
                x1={HEADEND[0]}
                y1={HEADEND[1]}
                x2={lx}
                y2={ly}
                className="townmap__strand"
                strokeDasharray={`${length * lit} ${length}`}
                aria-hidden="true"
              />
              <circle cx={lx} cy={ly} r={a.status === 'gathering' ? 6 : 8} className="townmap__node" aria-hidden="true" />
            </g>
          )
        })}
        {streets.map((s) => (
          <polyline key={s.id} points={s.path} className="townmap__street" aria-hidden="true" />
        ))}
        <g aria-hidden="true">
          <rect x={HEADEND[0] - 11} y={HEADEND[1] - 11} width="22" height="22" rx="3" className="townmap__headend" />
          {!compact && (
            <text x={HEADEND[0]} y={HEADEND[1] - 18} textAnchor="middle" className="townmap__headend-label">
              Headend
            </text>
          )}
        </g>
      </svg>
      {!compact && (
        <figcaption className="townmap__legend">
          <span className="legend legend--live">Live</span>
          <span className="legend legend--confirmed">Build confirmed</span>
          <span className="legend legend--gathering">Gathering: strand lights up as pledges reach 35%</span>
        </figcaption>
      )}
    </figure>
  )
}

