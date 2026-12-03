import { STATUS_TEXT, coverText, shelfFill } from '../lib/format.js'

const SLOTS = 12 // 3 columns x 4 rows of tins per compartment

/** Stacks tins from the bottom left; the number shown follows days of cover. */
export function tinCount(days) {
  return Math.round(shelfFill(days) * SLOTS)
}

function Tins({ count }) {
  const tins = []
  for (let i = 0; i < count; i += 1) {
    const col = i % 3
    const row = Math.floor(i / 3)
    const x = 14 + col * 32
    const y = 76 - row * 22
    tins.push(
      <g key={i} transform={`translate(${x} ${y})`}>
        <rect width="26" height="20" rx="3" className="tin__body" />
        <rect y="6" width="26" height="8" className="tin__label" />
      </g>,
    )
  }
  return (
    <svg className="compartment__art" viewBox="0 0 124 100" aria-hidden="true" focusable="false">
      <rect x="2" y="2" width="120" height="96" rx="4" className="compartment__back" />
      {tins}
      <rect x="0" y="96" width="124" height="4" className="compartment__board" />
    </svg>
  )
}

export default function Shelf({ categories, compact = false }) {
  return (
    <ul className={`shelf ${compact ? 'shelf--compact' : ''}`} aria-label="Stock on our shelves today">
      {categories.map((c) => (
        <li key={c.category} className={`compartment compartment--${c.status}`}>
          <Tins count={tinCount(c.days_of_cover)} />
          <div className="ticket">
            <span className="ticket__name">{c.label}</span>
            <span className="ticket__cover">{coverText(c.days_of_cover)}</span>
            <span className={`pill pill--${c.status}`}>{STATUS_TEXT[c.status]}</span>
          </div>
        </li>
      ))}
    </ul>
  )
}
