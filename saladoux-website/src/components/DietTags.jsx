import { DIET_SHORT, DIETS } from '../lib/cafe.js'

/** Saladoux's own menu labels, (vg) and (gf), spelled out for screen readers. */
export default function DietTags({ diets, className = '' }) {
  const order = Object.keys(DIETS).filter((d) => diets.includes(d))
  if (!order.length) return null
  return (
    <ul className={`diet-tags ${className}`} aria-label="Labelled">
      {order.map((d) => (
        <li key={d} className={`diet-tag diet-tag--${d}`}>
          <abbr title={DIETS[d]}>{DIET_SHORT[d]}</abbr>
          <span className="sr-only">{DIETS[d]}</span>
        </li>
      ))}
    </ul>
  )
}
