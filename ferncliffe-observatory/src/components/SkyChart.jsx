import { moonPath } from './MoonGlyph.jsx'
import { compass, conName } from '../lib/sky.js'
import { formatDate, formatTime } from '../lib/time.js'

const DEG = Math.PI / 180

/** Zenith-centred stereographic projection: the horizon is the rim, north at the top and east on the left (as when you lie on your back with your head to the north). */
export function project(alt, az, radius) {
  const r = radius * Math.tan(((90 - alt) / 2) * DEG)
  return { x: -r * Math.sin(az * DEG), y: -r * Math.cos(az * DEG) }
}

const starRadius = (mag) => Math.max(0.7, 3.6 - mag * 0.8)

/** Names the brightest stars first and skips any label that would overlap one already placed. */
export function placeLabels(stars, at) {
  const placed = []
  const names = new Set()
  for (const star of [...stars].sort((a, b) => a.mag - b.mag)) {
    const p = at(star)
    const box = { x1: p.x + 4, x2: p.x + 6 + star.name.length * 6.2, y1: p.y - 13, y2: p.y }
    if (placed.some((b) => box.x1 < b.x2 && box.x2 > b.x1 && box.y1 < b.y2 && box.y2 > b.y1)) continue
    placed.push(box)
    names.add(star.name)
  }
  return names
}

export function describe(sky) {
  const where = (o) => `${o.alt < 20 ? 'low in the' : o.alt > 60 ? 'high in the' : 'in the'} ${compass(o.az)}`
  const parts = []
  if (sky.moon.alt > 0) parts.push(`the Moon (${sky.moon.name.toLowerCase()}) ${where(sky.moon)}`)
  for (const p of sky.planets.filter((x) => x.alt > 3 && x.fromSun > 12)) parts.push(`${p.name} ${where(p)}`)
  const bright = sky.stars.filter((x) => x.alt > 10 && x.mag < 0.9).sort((a, b) => a.mag - b.mag).slice(0, 4)
  for (const s of bright) parts.push(`${s.name} ${where(s)}`)
  const up = sky.lines.filter((c) => c.segments.every(([a, b]) => a.alt > 5 && b.alt > 5)).map((c) => c.name)
  return `${sky.darkness === 'dark' ? 'Dark sky' : sky.darkness[0].toUpperCase() + sky.darkness.slice(1)}. ${parts.length ? `You can see ${parts.join(', ')}.` : ''} ${up.length ? `Constellations up: ${up.join(', ')}.` : ''}`.trim()
}

export default function SkyChart({ sky, size = 420, lines = true, labels = true, ring = false, id = 'sky', className = '' }) {
  const pad = ring ? 34 : 18
  const R = size / 2 - pad
  const visible = (o) => o.alt > -0.5
  const at = (o) => project(Math.max(o.alt, 0), o.az, R)
  const tint = { day: 'var(--chart-day)', 'civil twilight': 'var(--chart-twilight)', 'nautical twilight': 'var(--chart-dusk)' }[sky.darkness] ?? 'var(--chart-night)'
  const labelled = labels ? placeLabels(sky.stars.filter((s) => visible(s) && s.mag < 1.0), at) : new Set()
  const title = `Sky over Ferncliffe Moor, ${formatDate(sky.date, { weekday: 'short', day: 'numeric', month: 'short' })} at ${formatTime(sky.date)}`

  return (
    <svg
      className={`sky-chart ${className}`.trim()}
      viewBox={`${-size / 2} ${-size / 2} ${size} ${size}`}
      role="img"
      aria-labelledby={`${id}-title ${id}-desc`}
    >
      <title id={`${id}-title`}>{title}</title>
      <desc id={`${id}-desc`}>{describe(sky)}</desc>
      <defs>
        <radialGradient id={`${id}-glow`}>
          <stop offset="70%" stopColor={tint} />
          <stop offset="100%" stopColor="var(--chart-horizon)" />
        </radialGradient>
        <clipPath id={`${id}-clip`}><circle r={R} /></clipPath>
      </defs>

      {ring && (
        <g className="sky-chart__ring" aria-hidden="true">
          <circle r={R + 22} className="sky-chart__ring-band" />
          {Array.from({ length: 36 }, (_, i) => {
            const a = i * 10 * DEG
            const long = i % 9 === 0
            const r1 = R + 4
            const r2 = R + (long ? 14 : 9)
            return <line key={i} x1={-r1 * Math.sin(a)} y1={-r1 * Math.cos(a)} x2={-r2 * Math.sin(a)} y2={-r2 * Math.cos(a)} className={long ? 'sky-chart__tick sky-chart__tick--long' : 'sky-chart__tick'} />
          })}
        </g>
      )}

      <circle r={R} fill={`url(#${id}-glow)`} className="sky-chart__disc" />
      <g clipPath={`url(#${id}-clip)`}>
        {[30, 60].map((alt) => <circle key={alt} r={R * Math.tan(((90 - alt) / 2) * DEG)} className="sky-chart__grid" />)}

        {lines && sky.lines.map((c) => c.segments.map(([a, b]) => (visible(a) || visible(b)) && (
          <line key={`${a.name}-${b.name}`} {...{ x1: at(a).x, y1: at(a).y, x2: at(b).x, y2: at(b).y }} className="sky-chart__line" />
        )))}

        {sky.stars.filter(visible).map((s) => {
          const p = at(s)
          return (
            <g key={s.name} className="sky-chart__star">
              <circle cx={p.x} cy={p.y} r={starRadius(s.mag) * (size / 420)} />
              <title>{`${s.name} in ${conName(s.con)}, magnitude ${s.mag}`}</title>
              {labelled.has(s.name) && <text x={p.x + 5} y={p.y - 4} className="sky-chart__label">{s.name}</text>}
            </g>
          )
        })}

        {sky.deepSky.filter(visible).map((o) => {
          const p = at(o)
          return (
            <g key={o.id} className={`sky-chart__dso ${o.washedOut ? 'sky-chart__dso--faint' : ''}`}>
              <ellipse cx={p.x} cy={p.y} rx="4" ry="2.6" />
              <title>{`${o.name} (${o.id}), ${o.kind}`}</title>
            </g>
          )
        })}

        {sky.planets.filter(visible).map((pl) => {
          const p = at(pl)
          return (
            <g key={pl.name} className="sky-chart__planet">
              <circle cx={p.x} cy={p.y} r={Math.max(2.4, 3.8 - pl.mag * 0.4)} />
              <title>{pl.name}</title>
              {labels && <text x={p.x + 6} y={p.y + 4} className="sky-chart__label sky-chart__label--planet">{pl.name}</text>}
            </g>
          )
        })}

        {visible(sky.moon) && (
          <g className="sky-chart__moon" transform={`translate(${at(sky.moon).x} ${at(sky.moon).y})`}>
            <circle r="8" className="sky-chart__moon-dark" />
            <path d={moonPath(8, sky.moon.illumination, sky.moon.waxing)} className="sky-chart__moon-lit" />
            <title>{`Moon, ${sky.moon.name}, ${Math.round(sky.moon.illumination * 100)}% lit`}</title>
          </g>
        )}
      </g>
      <circle r={R} className="sky-chart__rim" />
      {[['N', 0], ['E', 90], ['S', 180], ['W', 270]].map(([label, az]) => {
        const r = R + (ring ? 26 : 10)
        return (
          <text key={label} x={-r * Math.sin(az * DEG)} y={-r * Math.cos(az * DEG)} className="sky-chart__compass" dominantBaseline="central" textAnchor="middle" aria-hidden="true">
            {label}
          </text>
        )
      })}
    </svg>
  )
}
