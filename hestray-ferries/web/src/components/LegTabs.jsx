import { portName, useShip } from '../lib/ship.js'

/** Chooses which half of the crossing the deck plan shows. */
export function LegTabs({ route, leg, onChange }) {
  const { data: ship } = useShip()
  return (
    <div className="legs" role="group" aria-label="Part of the crossing">
      {[0, 1].map((n) => (
        <button key={n} type="button" aria-pressed={leg === n} onClick={() => onChange(n)}>
          {portName(ship, route[n])} to {portName(ship, route[n + 1])}
        </button>
      ))}
    </div>
  )
}
