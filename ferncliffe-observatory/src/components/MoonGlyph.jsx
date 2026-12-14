/** The Moon's lit shape for an illuminated fraction: a limb half-circle plus an elliptical terminator. */
export function moonPath(r, illumination, waxing) {
  const k = Math.min(1, Math.max(0, illumination))
  const rx = Math.abs(1 - 2 * k) * r
  const limb = waxing ? 1 : 0
  const sweep = k < 0.5 ? (waxing ? 0 : 1) : (waxing ? 1 : 0)
  return `M 0 ${-r} A ${r} ${r} 0 0 ${limb} 0 ${r} A ${rx.toFixed(3)} ${r} 0 0 ${sweep} 0 ${-r} Z`
}

export default function MoonGlyph({ illumination, waxing, size = 48, label }) {
  const r = size / 2 - 2
  return (
    <svg className="moon-glyph" width={size} height={size} viewBox={`${-size / 2} ${-size / 2} ${size} ${size}`} role="img" aria-label={label}>
      <circle r={r} className="moon-glyph__dark" />
      {illumination > 0.005 && <path d={moonPath(r, illumination, waxing)} className="moon-glyph__lit" />}
    </svg>
  )
}
