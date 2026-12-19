import { percent } from '../lib/format.js'

/** One ribbon per street: a strand of premises, the pledged ones lit. */
export default function StreetRibbons({ streets }) {
  return (
    <ol className="ribbons">
      {streets.map((s) => (
        <li key={s.id} className="ribbon">
          <div className="ribbon__head">
            <span className="ribbon__name">{s.name}</span>
            <span className="ribbon__postcode">{s.postcode}</span>
            <span className="ribbon__count">
              {s.pledged} of {s.premises} <span className="ribbon__pct">({percent(s.take_up)})</span>
            </span>
          </div>
          <svg className="ribbon__strand" viewBox={`0 0 ${s.premises * 6} 10`} preserveAspectRatio="none" aria-hidden="true">
            {Array.from({ length: s.premises }, (_, i) => (
              <rect key={i} x={i * 6} y="0" width="5" height="10" className={i < s.pledged ? 'is-lit' : ''} />
            ))}
          </svg>
        </li>
      ))}
    </ol>
  )
}
