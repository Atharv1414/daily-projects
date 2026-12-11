import { litresLabel } from '../lib/catalogue.js'

/** Draws the tins in a pack combination, sized by volume, with the lid in the paint colour. */
export default function TinStack({ packs, hex = '#7f9fb0' }) {
  const tins = packs.flatMap((p) => Array.from({ length: Math.min(p.count, 6) }, (_, i) => ({ ...p, i })))
  const extra = packs.reduce((n, p) => n + Math.max(0, p.count - 6), 0)
  let x = 8
  const drawn = tins.map((t, k) => {
    const h = 40 + Math.sqrt(t.litres) * 26
    const w = 30 + Math.sqrt(t.litres) * 16
    const tin = { ...t, x, w, h, k }
    x += w + 10
    return tin
  })
  const width = Math.max(120, x + (extra ? 40 : 0))
  return (
    <svg viewBox={`0 0 ${width} 140`} className="tins" role="img"
      aria-label={packs.map((p) => `${p.count} × ${litresLabel(p.litres)}`).join(', ')}>
      {drawn.map((t) => (
        <g key={t.k}>
          <rect x={t.x} y={130 - t.h} width={t.w} height={t.h} rx="3" className="tins__body" />
          <rect x={t.x - 2} y={126 - t.h} width={t.w + 4} height="8" rx="2" fill={hex} stroke="rgb(0 0 0 / 25%)" />
          <rect x={t.x + 4} y={130 - t.h * 0.62} width={t.w - 8} height={t.h * 0.34} fill={hex} />
          <text x={t.x + t.w / 2} y={128} textAnchor="middle" className="tins__label">{litresLabel(t.litres)}</text>
        </g>
      ))}
      {extra > 0 && <text x={x + 4} y="100" className="tins__more">+{extra}</text>}
    </svg>
  )
}
