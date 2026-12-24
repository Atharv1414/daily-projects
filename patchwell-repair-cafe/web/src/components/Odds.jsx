import { evidence, verdict } from '../lib/words.js'

/** Ten buttons, sewn on for the ones that get mended and missing for the ones that don't. */
export function Buttons({ count, label }) {
  return (
    <svg className="buttons" viewBox="0 0 300 30" role="img" aria-label={label ?? `About ${count} in 10`}>
      {Array.from({ length: 10 }, (_, i) => (
        <g key={i} transform={`translate(${15 + i * 30} 15)`} className={i < count ? 'is-on' : ''}>
          <circle r="11.5" />
          {i < count ? <path d="M-4 -4l8 8M4 -4l-8 8" /> : <path d="M-2.5 -2.5l5 5M2.5 -2.5l-5 5" />}
        </g>
      ))}
    </svg>
  )
}

export default function Odds({ odds }) {
  return (
    <div className="odds">
      <p className="odds__headline">
        <strong>{verdict(odds)}.</strong> About {odds.out_of_ten} in 10 get mended.
      </p>
      <Buttons count={odds.out_of_ten} />
      <p className="odds__evidence">{evidence(odds)}</p>
    </div>
  )
}
