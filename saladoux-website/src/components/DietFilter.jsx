import { DIETS } from '../lib/cafe.js'

export default function DietFilter({ value, onChange, name = 'diet' }) {
  return (
    <fieldset className="chips">
      <legend className="sr-only">Show food that is</legend>
      {[['', 'Everything'], ...Object.entries(DIETS)].map(([k, label]) => (
        <label key={k || 'all'} className="chip">
          <input type="radio" name={name} value={k} checked={value === k} onChange={() => onChange(k)} />
          <span>{label}</span>
        </label>
      ))}
    </fieldset>
  )
}
