import { platter, share, wedge } from './arrange.js'

const Pieces = ({ pieces, drop = false }) =>
  pieces.map((p, i) => (
    <use
      key={i}
      href={`#p-${p.name}`}
      transform={`translate(${p.x} ${p.y}) rotate(${p.turn}) scale(${p.scale})`}
      className={drop ? 'drop' : undefined}
      style={drop ? { animationDelay: `${Math.min(i * 14, 420)}ms` } : undefined}
    />
  ))

const heaps = new Map()
const heapFor = (id) => {
  if (!heaps.has(id)) heaps.set(id, platter(id, 98, 62))
  return heaps.get(id)
}

/** A dish on the counter: a heap of cut-paper food on an oval platter. Decorative; the name sits beside it. */
export function Platter({ id, className = '' }) {
  const { bed, pieces } = heapFor(id)
  return (
    <svg className={`platter ${className}`} viewBox="-150 -100 300 200" aria-hidden="true" focusable="false">
      <path className="platter__dish" d="M-138-8C-136-62-80-90-4-91 74-92 134-62 138-6 140 50 82 89 2 91-78 92-140 52-138-8z" />
      <path className="platter__well" d="M-124-6C-122-54-72-78-3-79 68-80 121-54 124-5 125 44 74 77 2 79-70 80-126 46-124-6z" />
      <path fill={bed} d="M-108-4C-106-46-62-68-2-69 60-70 106-46 108-4 109 38 64 67 2 69-62 70-110 40-108-4z" />
      <Pieces pieces={pieces} />
    </svg>
  )
}

/**
 * The customer's bowl from above. Each salad fills its share and pieces fall in as it is added.
 * Empty shares show how many salads are still to choose.
 */
export function Bowl({ salads, size, toppings = [], label, className = '' }) {
  const r = 96
  return (
    <svg className={`bowl ${className}`} viewBox="-130 -130 260 260" role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : 'true'} focusable="false">
      <path className="bowl__rim" d="M-126-3C-126-72-71-125 1-126 73-126 126-70 126 1 126 73 70 126-1 126-72 126-127 70-126-3z" />
      <path className="bowl__lip" d="M-116-2C-116-66-65-115 1-116 67-116 116-64 116 1 116 67 65 116-1 116-66 116-117 64-116-2z" />
      <circle className="bowl__inside" r="107" />
      {Array.from({ length: size }, (_, i) => (salads[i] ? null : <path key={i} className="bowl__empty" d={wedge(i, size, 98)} />))}
      {salads.map((id, i) => <path key={`${id}${i}`} fill={share(id, i, size, r).bed} d={wedge(i, size, 105)} />)}
      {salads.map((id, i) => <g key={`${id}${i}/${size}`}><Pieces drop pieces={share(id, i, size, r).pieces} /></g>)}
      {toppings.map((id, i) => <g key={id} transform={`translate(${i ? -34 : 30} ${i ? 34 : -26}) scale(.78)`}><Pieces drop pieces={platter(id, 44, 40, 0.45).pieces} /></g>)}
    </svg>
  )
}
