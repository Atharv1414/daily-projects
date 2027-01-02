import { useId } from 'react'
import { plural } from '../lib/format.js'
import { portName, useShip } from '../lib/ship.js'
import { Vehicle } from './Vehicle.jsx'

const LANE = 260
const PAD = 90
const STERN = 210 // between the lanes and the ramp, where the lane numbers are painted

/** Where a letter can go without landing on a skylight, a roof box or a tow bar. */
const LETTER = { roofbox: 0.59, camper: 0.34, caravan: 0.9, lorry: 0.6, van: 0.5 }

/** "Lane 2: 3 vehicles for Outer Hesk, then yours, then 2 for Hestray." */
export function describeLane(ship, route, spots, number) {
  const here = spots.filter((s) => s.lane === number).sort((a, b) => a.start_cm - b.start_cm)
  if (!here.length) return `Lane ${number}: empty.`
  const runs = []
  for (const spot of here) {
    const last = runs.at(-1)
    if (!spot.yours && last && !last.yours && last.alight === spot.alight) last.count += 1
    else runs.push({ yours: spot.yours, alight: spot.alight, count: 1 })
  }
  const words = runs.map((r) =>
    r.yours ? 'yours' : `${plural(r.count, 'vehicle')} for ${portName(ship, route[r.alight])}`,
  )
  return `Lane ${number}: ${words.join(', then ')}.`
}

/** The car deck from above, to scale along its length. The ramp is on the right. */
export function DeckPlan({ spots = [], route, caption, busy = false }) {
  const { data: ship } = useShip()
  const title = useId()
  if (!ship) return <div className="deck deck--blank" aria-hidden="true" />
  const longest = Math.max(...ship.lanes.map((l) => l.length))
  const width = PAD + longest + STERN + 200
  const height = ship.lanes.length * LANE + PAD * 2
  const y = (number) => PAD + (number - 1) * LANE
  // Shorter lanes start further from the bow, where the hull narrows.
  const lanes = ship.lanes.map((lane) => ({ ...lane, x: PAD + longest - lane.length }))
  const laneOf = (number) => lanes.find((l) => l.number === number)
  return (
    <figure className={`deck${busy ? ' deck--busy' : ''}`}>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-labelledby={title}>
        <title id={title}>
          {`Car deck from above, from the closed end to the ramp. ${lanes.map((l) => describeLane(ship, route, spots, l.number)).join(' ')}`}
        </title>
        <path
          className="deck__hull"
          d={`M${width - 200} 20H${longest * 0.26}C${longest * 0.06} 20 20 ${height * 0.14} 20 ${height / 2}S${longest * 0.06} ${height - 20} ${longest * 0.26} ${height - 20}H${width - 200}z`}
        />
        <path className="deck__ramp" d={`M${width - 192} 70h172v${height - 140}h-172z`} />
        {[1, 2, 3, 4, 5].map((n) => (
          <path key={n} className="deck__rib" d={`M${width - 192 + n * 29} 86v${height - 172}`} />
        ))}
        {lanes.map((lane) => (
          <g key={lane.number}>
            <rect className={`deck__lane${lane.height < 300 ? ' deck__lane--low' : ''}`} x={lane.x} y={y(lane.number) + 8} width={lane.length} height={LANE - 16} rx="6" />
            <text className="deck__number" x={PAD + longest + STERN / 2} y={y(lane.number) + LANE / 2 + 62} textAnchor="middle">{lane.number}</text>
          </g>
        ))}
        {lanes.slice(1).map((lane) => (
          <path key={lane.number} className="deck__paint" d={`M${Math.max(lane.x, laneOf(lane.number - 1).x)} ${y(lane.number)}H${PAD + longest}`} />
        ))}
        {spots.map((spot, i) => {
          const lane = laneOf(spot.lane)
          const kind = spot.yours ? 'yours' : spot.alight === 2 ? 'far' : 'near'
          const x = lane.x + spot.start_cm + 20
          return (
            <g key={spot.yours ? `yours-${spot.lane}-${spot.start_cm}` : i} transform={`translate(${x} ${y(spot.lane)})`}>
              <g className={`deck__veh deck__veh--${kind}`}>
                <Vehicle type={spot.vehicle} length={spot.length_cm} lane={LANE} />
                {!spot.yours && spot.length_cm > 330 && (
                  <text x={spot.length_cm * (LETTER[spot.vehicle] ?? 0.56)} y={LANE / 2 + 34} textAnchor="middle">{portName(ship, route[spot.alight])[0]}</text>
                )}
              </g>
            </g>
          )
        })}
      </svg>
      <figcaption>
        <ul className="key">
          {spots.some((s) => s.yours) && <li><i className="key__swatch key__swatch--yours" />Yours</li>}
          {spots.some((s) => !s.yours && s.alight === 1) && <li><i className="key__swatch key__swatch--near" />Off at {portName(ship, route[1])}</li>}
          {spots.some((s) => !s.yours && s.alight === 2) && <li><i className="key__swatch key__swatch--far" />Off at {portName(ship, route[2])}</li>}
          <li><i className="key__swatch key__swatch--low" />Low ceiling</li>
        </ul>
        {caption && <p>{caption}</p>}
      </figcaption>
    </figure>
  )
}
