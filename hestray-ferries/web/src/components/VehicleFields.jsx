import { useId } from 'react'
import { useShip } from '../lib/ship.js'
import { FOOT } from '../lib/trip.js'
import { Vehicle } from './Vehicle.jsx'

function Measure({ label, hint, value, error, onChange }) {
  const id = useId()
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="field__unit">
        <input id={id} inputMode="decimal" autoComplete="off" value={value} aria-invalid={Boolean(error)} aria-describedby={`${id}-hint`} onChange={(e) => onChange(e.target.value)} />
        <span aria-hidden="true">metres</span>
      </div>
      <p id={`${id}-hint`} className={error ? 'field__error' : 'field__hint'}>{error ?? hint}</p>
    </div>
  )
}

/** Which vehicle, and how big it really is. */
export function VehicleFields({ trip, errors, onChange, foot = false }) {
  const { data: ship } = useShip()
  const name = useId()
  const options = foot ? [...ship.vehicles, { code: FOOT, name: 'On foot' }] : ship.vehicles
  const pick = (kind) =>
    onChange({ ...trip, type: kind.code, length: kind.length ? String(kind.length / 100) : '', height: kind.height ? String(kind.height / 100) : '' })
  return (
    <div className="vehicle-fields">
      <fieldset className="picker">
        <legend>What are you bringing?</legend>
        <div className="picker__options">
          {options.map((kind) => (
            <label key={kind.code} className="picker__option">
              <input type="radio" name={name} checked={trip.type === kind.code} onChange={() => pick(kind)} />
              <span className="picker__face">
                {kind.code === FOOT ? (
                  <svg viewBox="0 0 1200 260" aria-hidden="true"><g className="veh"><circle cx="100" cy="130" r="58" /><circle cx="260" cy="130" r="42" /></g></svg>
                ) : (
                  <svg viewBox="0 0 1200 260" aria-hidden="true"><Vehicle type={kind.code} length={kind.length} /></svg>
                )}
                {kind.name}
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      {trip.type !== FOOT && (
        <div className="measures">
          <Measure label="Length" hint="Bumper to bumper, with bikes or tow bar" value={trip.length} error={errors.length} onChange={(length) => onChange({ ...trip, length })} />
          <Measure label="Height" hint="With anything on the roof" value={trip.height} error={errors.height} onChange={(height) => onChange({ ...trip, height })} />
        </div>
      )}
    </div>
  )
}
