import { DIET_SHORT, DIETS } from '../lib/cafe.js'

/** The café's own (vg) and (gf) marks, read out in full. */
export function DietTags({ diet }) {
  if (!diet.length) return null
  return (
    <span className="diets">
      {diet.map((d) => <span key={d} className="diet"><span aria-hidden="true">({DIET_SHORT[d]})</span><span className="sr-only">{DIETS[d]}</span></span>)}
    </span>
  )
}

export function DietFilter({ value, onChange }) {
  return (
    <fieldset className="chips">
      <legend className="sr-only">Show</legend>
      {[['', 'All salads'], ...Object.entries(DIETS)].map(([id, label]) => (
        <label key={id} className="chip"><input type="radio" name="diet" value={id} checked={value === id} onChange={() => onChange(id)} /><span>{label}</span></label>
      ))}
    </fieldset>
  )
}

/** What we can honestly say about allergens: the full list, or that it is not known yet. */
export function Allergens({ list, className = '' }) {
  return (
    <p className={`allergens ${className}`}>
      {list === null ? 'Allergens not confirmed yet' : list.length ? <><b>Contains</b> {list.join(', ')}</> : 'None of the 14 allergens in the ingredients'}
    </p>
  )
}
