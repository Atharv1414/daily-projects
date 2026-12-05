/**
 * Hand-drawn timber: wavy grain lines generated from a seed, so each timber always looks
 * the same and no images are needed.
 */
import { useId } from 'react'

export const TIMBER_TONES = {
  oak: { fill: '#c99b63', line: '#9a6f3c' },
  walnut: { fill: '#6b4430', line: '#3f2618' },
  iroko: { fill: '#a8723f', line: '#7a4d24' },
  beech: { fill: '#e2bf8f', line: '#b89160' },
}

function rng(seed) {
  let s = seed >>> 0
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0
    return s / 2 ** 32
  }
}

export function grainPaths(seed, width, height, count = 9) {
  const r = rng(seed)
  const paths = []
  for (let i = 0; i < count; i += 1) {
    const y0 = ((i + 0.5) / count) * height + (r() - 0.5) * (height / count)
    const amp = (height / count) * (0.15 + r() * 0.35)
    const waves = 1 + Math.floor(r() * 3)
    let d = `M0 ${y0.toFixed(1)}`
    const steps = 8
    for (let s = 1; s <= steps; s += 1) {
      const x = (s / steps) * width
      const y = y0 + Math.sin((s / steps) * Math.PI * waves + r()) * amp
      d += ` L${x.toFixed(1)} ${y.toFixed(1)}`
    }
    paths.push(d)
  }
  return paths
}

/** A <pattern> you can fill shapes with. `vertical` turns the grain for return pieces. */
export function GrainPattern({ id, timber, vertical = false }) {
  const tone = TIMBER_TONES[timber] ?? TIMBER_TONES.oak
  const paths = grainPaths(timber.length * 97 + 13, 400, 120)
  return (
    <pattern id={id} patternUnits="userSpaceOnUse" width="400" height="120" patternTransform={vertical ? 'rotate(90)' : undefined}>
      <rect width="400" height="120" fill={tone.fill} />
      {paths.map((d) => (
        <path key={d} d={d} fill="none" stroke={tone.line} strokeWidth="2.2" strokeOpacity="0.55" />
      ))}
    </pattern>
  )
}

export function Swatch({ timber, size = 72, label }) {
  const id = useId().replace(/:/g, '')
  return (
    <svg className="swatch" width={size} height={size * 0.6} viewBox="0 0 400 240" role={label ? 'img' : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      <defs>
        <GrainPattern id={`g${id}`} timber={timber} />
      </defs>
      <rect width="400" height="240" rx="12" fill={`url(#g${id})`} />
    </svg>
  )
}
