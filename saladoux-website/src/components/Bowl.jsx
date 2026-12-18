import { saladById } from '../lib/bowl.js'
import { C, INNER, pieces, speckles, wedge } from '../lib/bowlArt.js'

/**
 * A kraft takeaway bowl seen from above, like Saladoux's own. Each salad fills a wedge in its own
 * colour; empty slots are dashed. Toppings are scattered on top. Decorative unless given a title.
 */
export default function Bowl({ salads, slots = salads.length, toppings = [], title, className = '' }) {
  const n = Math.max(1, slots)
  return (
    <svg className={`bowl ${className}`} viewBox="0 0 200 200" role={title ? 'img' : undefined} aria-label={title} aria-hidden={title ? undefined : 'true'}>
      <circle cx={C} cy={C + 4} r="92" className="bowl__shadow" />
      <circle cx={C} cy={C} r="92" className="bowl__rim" />
      <circle cx={C} cy={C} r="89" className="bowl__gild" />
      <circle cx={C} cy={C} r="84" className="bowl__gild bowl__gild--inner" />
      <circle cx={C} cy={C} r={INNER + 6} className="bowl__inside" />
      {Array.from({ length: n }, (_, i) => {
        const s = salads[i] ? saladById(salads[i]) : null
        if (!s) return <path key={`e${i}`} d={wedge(i, n)} className="bowl__empty" />
        return (
          <g key={s.id}>
            <path d={wedge(i, n)} fill={s.colour} />
            {speckles(s.id, i, n).map((p, k) => <circle key={k} cx={p.x} cy={p.y} r={p.r} fill="#fff" opacity={p.o * 0.55} />)}
          </g>
        )
      })}
      {toppings.map((t, ti) =>
        pieces(t, ti).map((p, k) => (
          <rect key={`${t}${k}`} x={p.x - 6} y={p.y - 4.5} width="12" height="9" rx="4" transform={`rotate(${p.a} ${p.x} ${p.y})`} className={`bowl__topping bowl__topping--${t}`} />
        )),
      )}
    </svg>
  )
}
