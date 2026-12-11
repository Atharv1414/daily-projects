import { useState } from 'react'
import { COLOURS } from '../lib/catalogue.js'
import { inkOn } from '../lib/colour.js'

/**
 * The hero: a fan deck of colour cards pivoting on a brass rivet. Hovering or focusing a blade lifts it and
 * names the colour; each blade links to that colour. With reduced motion the blades do not swing.
 */
export default function FanDeck({ slugs }) {
  const blades = slugs.map((s) => COLOURS.find((c) => c.slug === s)).filter(Boolean)
  const [active, setActive] = useState(null)
  const spread = 104
  const step = spread / Math.max(1, blades.length - 1)
  return (
    <figure className="fan" aria-label="A fan deck of Fennick colours">
      <svg viewBox="0 0 420 380" className="fan__svg">
        {blades.map((c, i) => {
          const angle = -spread / 2 + i * step
          const lifted = active === c.slug
          return (
            <a key={c.slug} href={`#/colour/${c.slug}`} aria-label={`${c.name}, ${c.number}`}
              onMouseEnter={() => setActive(c.slug)} onMouseLeave={() => setActive(null)}
              onFocus={() => setActive(c.slug)} onBlur={() => setActive(null)}
              className="fan__blade" style={{ transform: `rotate(${angle}deg) translateY(${lifted ? -16 : 0}px)` }}>
              <rect x="185" y="40" width="50" height="290" fill={c.hex} stroke="rgb(0 0 0 / 14%)" />
              <text x="190" y="58" transform="rotate(90 190 58)" fill={inkOn(c.hex)} className="fan__text" aria-hidden="true">{c.name}</text>
            </a>
          )
        })}
        <circle cx="210" cy="306" r="9" className="fan__rivet" />
      </svg>
      <figcaption className="fan__caption" aria-live="polite">
        {active ? COLOURS.find((c) => c.slug === active)?.name : 'Point at a card to read it'}
      </figcaption>
    </figure>
  )
}
