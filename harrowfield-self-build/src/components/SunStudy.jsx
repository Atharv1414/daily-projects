import { useMemo } from 'react'
import { bearing } from '../lib/geometry.js'
import { formatClock, solarPosition, ukTime } from '../lib/sun.js'
import { litMask, shadowsAt } from '../lib/sunStudy.js'

const pts = (poly) => poly.map((q) => `${q.x.toFixed(2)},${(-q.y).toFixed(2)}`).join(' ')

function bounds(scene) {
  const all = [...scene.plot, ...scene.boxes.flatMap((b) => b.footprint)]
  const xs = all.map((p) => p.x)
  const ys = all.map((p) => -p.y)
  const pad = 6
  const x0 = Math.min(...xs) - pad
  const y0 = Math.min(...ys) - pad
  return { x0, y0, w: Math.max(...xs) - x0 + pad, h: Math.max(...ys) - y0 + pad }
}

/**
 * Plan view of one plot at one instant: the house, neighbours' houses, fences, the hedge, their shadows, and the
 * garden sample grid coloured by whether each square metre is in sun.
 */
export function SunStudy({ scene, site, year, month, day, minute }) {
  const sun = useMemo(() => solarPosition(ukTime(year, month, day, minute), site.lat, site.lon), [year, month, day, minute, site])
  const shadows = useMemo(() => shadowsAt(scene, sun), [scene, sun])
  const mask = useMemo(() => litMask(scene, sun), [scene, sun])
  const b = bounds(scene)
  const litShare = mask.length ? mask.filter(Boolean).length / mask.length : 0
  const toSun = bearing(sun.azimuth)
  const centre = { x: b.x0 + b.w / 2, y: b.y0 + b.h / 2 }
  const reach = Math.min(b.w, b.h) / 2 - 2
  const label = sun.elevation > 0
    ? `At ${formatClock(minute)} the sun is ${sun.elevation.toFixed(0)}° high in the ${compass(sun.azimuth)}; ${Math.round(litShare * 100)}% of the garden is in direct sun.`
    : `At ${formatClock(minute)} the sun is below the horizon.`

  return (
    <figure className="sunstudy">
      <svg viewBox={`${b.x0} ${b.y0} ${b.w} ${b.h}`} role="img" aria-label={label}>
        <polygon points={pts(scene.plot)} className="sunstudy__plot" />
        {scene.samples.map((p, i) => (
          <rect key={i} x={p.x - 0.45} y={-p.y - 0.45} width="0.9" height="0.9" className={mask[i] ? 'sunstudy__lit' : 'sunstudy__shade'} />
        ))}
        {shadows.map((s, i) => <polygon key={i} points={pts(s.polygon)} className={`sunstudy__shadow sunstudy__shadow--${s.kind}`} />)}
        {scene.boxes.map((box, i) => <polygon key={i} points={pts(box.footprint)} className={`sunstudy__box sunstudy__box--${box.kind}`} />)}
        {sun.elevation > 0 && (
          <g className="sunstudy__ray">
            <line x1={centre.x + toSun.x * reach} y1={centre.y - toSun.y * reach} x2={centre.x + toSun.x * (reach - 6)} y2={centre.y - toSun.y * (reach - 6)} />
            <circle cx={centre.x + toSun.x * reach} cy={centre.y - toSun.y * reach} r="1.6" />
          </g>
        )}
        <g className="sunstudy__north" transform={`translate(${b.x0 + 4} ${b.y0 + 6})`}>
          <path d="M0 -3.5 L1.8 2.5 L0 1.2 L-1.8 2.5 Z" />
          <text y="7">N</text>
        </g>
      </svg>
      <figcaption>{label}</figcaption>
    </figure>
  )
}

export function compass(azimuth) {
  const names = ['north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west']
  return names[Math.round(azimuth / 45) % 8]
}

/** Share of the garden in sun through the day, with the chosen time marked. */
export function DayChart({ profile, minute, rise, set }) {
  const w = 288
  const h = 60
  const path = profile.timeline.map((s, i) => `${i ? 'L' : 'M'}${(s.minute / 1440) * w},${h - s.lit * h}`).join(' ')
  return (
    <figure className="daychart">
      <svg viewBox={`0 -4 ${w} ${h + 18}`} role="img" aria-label={`Garden sunlight through the day: sunrise ${formatClock(rise)}, sunset ${formatClock(set)}, ${profile.meanHours.toFixed(1)} hours of sun on average across the garden.`}>
        <path d={`${path} L${w},${h} L0,${h} Z`} className="daychart__area" />
        <path d={path} className="daychart__line" />
        <line x1="0" x2={w} y1={h} y2={h} className="daychart__axis" />
        {[0, 6, 12, 18, 24].map((hr) => (
          <text key={hr} x={(hr / 24) * w} y={h + 12} className="daychart__tick" textAnchor={hr === 0 ? 'start' : hr === 24 ? 'end' : 'middle'}>{String(hr).padStart(2, '0')}:00</text>
        ))}
        <line x1={(minute / 1440) * w} x2={(minute / 1440) * w} y1="-4" y2={h} className="daychart__now" />
      </svg>
    </figure>
  )
}
