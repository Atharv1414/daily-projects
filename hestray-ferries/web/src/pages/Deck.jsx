import { useState } from 'react'
import { DeckPlan } from '../components/DeckPlan.jsx'
import { LegTabs } from '../components/LegTabs.jsx'
import { metres } from '../lib/format.js'
import { Link } from '../lib/router.jsx'
import { useShip } from '../lib/ship.js'

/** A small worked example: two go all the way, two get off at Hestray, two join there. */
const THROUGH = [
  { lane: 2, start_cm: 0, length_cm: 1050, vehicle: 'lorry', alight: 2 },
  { lane: 1, start_cm: 0, length_cm: 450, vehicle: 'car', alight: 2 },
]
const EXAMPLE = [
  [
    ...THROUGH,
    { lane: 2, start_cm: 1090, length_cm: 1150, vehicle: 'caravan', alight: 1 },
    { lane: 1, start_cm: 490, length_cm: 470, vehicle: 'roofbox', alight: 1 },
  ],
  [
    ...THROUGH,
    { lane: 2, start_cm: 1090, length_cm: 600, vehicle: 'camper', alight: 2 },
    { lane: 1, start_cm: 490, length_cm: 450, vehicle: 'car', alight: 2 },
  ],
]

const WAYS = [
  ['Count metres', '15.7%', '£876', 'Two boats in thirteen leave somebody on the pier with a ticket.'],
  ['Count metres, keep 15% back', '6.3%', '£767', 'Fewer, but still some, and each boat goes out with space nobody was offered.'],
  ['Give every booking a fixed lane', 'None', '£846', 'Safe. The early bookings end up in the wrong places.'],
  ['Park the ship again every time', 'None', '£869', 'What we do.'],
]

export function Deck() {
  const [leg, setLeg] = useState(0)
  const { data: ship, error } = useShip()
  return (
    <div className="page wrap">
      <h1 tabIndex={-1}>How the deck works</h1>
      <p className="lead">
        MV Tystie has one ramp. Whoever drives on first is the last to get off, so where you park depends on where you
        are going.
      </p>
      {error && <p className="notice" role="alert">{error.message}</p>}
      <LegTabs route={['KIL', 'HES', 'HSK']} leg={leg} onChange={setLeg} />
      <DeckPlan
        spots={EXAMPLE[leg]}
        route={['KIL', 'HES', 'HSK']}
        caption={
          leg === 0
            ? 'Vehicles for Outer Hesk go in first. Those for Hestray stand behind them, next to the ramp.'
            : 'At Hestray the near ones drive off and others take their space. The lorry and the car never move.'
        }
      />
      <section className="split" aria-labelledby="lanes">
        <div>
          <h2 id="lanes">The four lanes</h2>
          <p>The outer two run under the passenger deck, so the ceiling is low. They are shorter because the hull is narrower there.</p>
        </div>
        {ship && (
          <div className="table-box" role="region" aria-label="Lane sizes" tabIndex={0}>
            <table>
              <thead><tr><th scope="col">Lane</th><th scope="col">Length</th><th scope="col">Highest vehicle</th></tr></thead>
              <tbody>
                {ship.lanes.map((l) => (
                  <tr key={l.number}><th scope="row">{l.number}</th><td>{metres(l.length)}</td><td>{metres(l.height)}</td></tr>
                ))}
              </tbody>
            </table>
            <p className="small">Vehicles stand {metres(ship.gap_cm)} apart.</p>
          </div>
        )}
      </section>
      <section className="split" aria-labelledby="selling">
        <div>
          <h2 id="selling">Why we don’t just count metres</h2>
          <p>
            We tried four ways of selling the same deck to the same made-up queue, for 300 sailings with more people
            asking than there was room for.
          </p>
        </div>
        <div className="table-box" role="region" aria-label="Four ways to sell the deck" tabIndex={0}>
          <table>
            <thead><tr><th scope="col">Way of selling</th><th scope="col">Sailings that can’t be loaded</th><th scope="col">Fares a sailing</th></tr></thead>
            <tbody>
              {WAYS.map(([name, broken, fares, note]) => (
                <tr key={name}><th scope="row">{name}<span>{note}</span></th><td>{broken}</td><td>{fares}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <Link className="button" to="/sailings">Find a sailing</Link>
    </div>
  )
}
