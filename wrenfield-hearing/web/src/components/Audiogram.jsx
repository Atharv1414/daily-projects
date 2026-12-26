import { useRef } from 'react'
import { LOUDEST, margin, nudge, PITCHES, QUIETEST, SOUNDS } from '../lib/hearing.js'

const W = 640
const H = 480
const LEFT = 62
const TOP = 58
const RIGHT = 18
const BOTTOM = 14
const x = (hertz) => LEFT + 26 + (Math.log2(hertz / 250) / 5) * (W - LEFT - RIGHT - 52)
const y = (level) => TOP + ((level - QUIETEST) / (LOUDEST - QUIETEST)) * (H - TOP - BOTTOM)
const pitchName = (hertz) => (hertz < 1000 ? `${hertz}` : `${hertz / 1000}k`)
const spoken = (hertz) => (hertz < 1000 ? `${hertz} hertz` : `${hertz / 1000} kilohertz`)
const EARS = { right: 'Right ear', left: 'Left ear' }

/** Where each sound's letters go: its place on the chart, moved just enough not to cover another. */
const LETTERS = Object.entries(SOUNDS).map(([sound, [hertz, level]]) => ({ sound, x: x(hertz), y: y(level), half: 5 + sound.length * 5.5 }))
for (let round = 0; round < 60; round += 1) {
  for (const a of LETTERS) {
    for (const b of LETTERS) {
      if (a.sound >= b.sound) continue
      const across = a.half + b.half - Math.abs(a.x - b.x)
      const down = 18 - Math.abs(a.y - b.y)
      if (across <= 0 || down <= 0) continue
      const axis = across < down ? 'x' : 'y'
      const push = (Math.min(across, down) / 2 + 0.1) * (a[axis] < b[axis] ? 1 : -1)
      a[axis] -= push
      b[axis] += push
    }
  }
}

export default function Audiogram({ charts, onChange, place }) {
  const svg = useRef(null)
  const dragging = useRef(null)

  const levelAt = (event) => {
    const box = svg.current.getBoundingClientRect()
    const inside = ((event.clientY - box.top) / box.height) * H
    const level = QUIETEST + ((inside - TOP) / (H - TOP - BOTTOM)) * (LOUDEST - QUIETEST)
    return Math.min(LOUDEST, Math.max(QUIETEST, Math.round(level / 5) * 5))
  }
  const set = (ear, i, level) => onChange({ ...charts, [ear]: charts[ear].map((v, n) => (n === i ? level : v)) })
  const onKeyDown = (event, ear, i) => {
    const change = { ArrowDown: 5, ArrowRight: 5, ArrowUp: -5, ArrowLeft: -5, PageDown: 20, PageUp: -20 }[event.key]
    if (event.key === 'Home') set(ear, i, QUIETEST)
    else if (event.key === 'End') set(ear, i, LOUDEST)
    else if (change) onChange({ ...charts, [ear]: nudge(charts[ear], i, change) })
    else return
    event.preventDefault()
  }

  return (
    <svg
      ref={svg}
      className="audiogram"
      viewBox={`0 0 ${W} ${H}`}
      role="group"
      aria-label="Hearing chart. Twelve points, one for each pitch in each ear. Lower on the chart means a sound has to be louder."
      onPointerMove={(event) => dragging.current && set(dragging.current.ear, dragging.current.i, levelAt(event))}
      onPointerUp={() => { dragging.current = null }}
      onPointerCancel={() => { dragging.current = null }}
    >
      <g className="audiogram__grid" aria-hidden="true">
        {PITCHES.map((p) => <path key={p} d={`M${x(p)} ${TOP}V${H - BOTTOM}`} />)}
        {Array.from({ length: 7 }, (_, i) => i * 20 - 10).map((l) => <path key={l} d={`M${LEFT} ${y(l + 10)}H${W - RIGHT}`} />)}
        {PITCHES.map((p) => <text key={p} x={x(p)} y={TOP - 12} textAnchor="middle">{pitchName(p)}</text>)}
        {[0, 20, 40, 60, 80, 100].map((l) => <text key={l} x={LEFT - 10} y={y(l) + 5} textAnchor="end">{l}</text>)}
        <text x={W - RIGHT} y={22} textAnchor="end" className="audiogram__axis">Pitch in hertz: low to high</text>
        <text transform={`translate(15 ${TOP + 8}) rotate(-90)`} textAnchor="end" className="audiogram__axis">Louder, in decibels</text>
      </g>
      <g aria-hidden="true">
        {LETTERS.map((letter) => {
          const heard = Math.max(margin(letter.sound, charts.right, place), margin(letter.sound, charts.left, place)) > 0
          return (
            <text key={letter.sound} x={letter.x} y={letter.y + 6} textAnchor="middle"
              className={heard ? 'audiogram__sound' : 'audiogram__sound audiogram__sound--lost'}>
              {letter.sound}
            </text>
          )
        })}
      </g>
      {['left', 'right'].map((ear) => (
        <g key={ear} className={`ear ear--${ear}`}>
          <polyline aria-hidden="true" points={charts[ear].map((v, i) => `${x(PITCHES[i])},${y(v)}`).join(' ')} />
          {charts[ear].map((value, i) => (
            <g
              key={PITCHES[i]}
              className="ear__point"
              transform={`translate(${x(PITCHES[i])} ${y(value)})`}
              role="slider"
              tabIndex={0}
              aria-orientation="vertical"
              aria-label={`${EARS[ear]}, ${spoken(PITCHES[i])}`}
              aria-valuemin={QUIETEST}
              aria-valuemax={LOUDEST}
              aria-valuenow={value}
              aria-valuetext={`${value} decibels`}
              onKeyDown={(event) => onKeyDown(event, ear, i)}
              onPointerDown={(event) => {
                dragging.current = { ear, i }
                svg.current.setPointerCapture?.(event.pointerId)
                event.currentTarget.focus()
                event.preventDefault()
              }}
            >
              <rect x="-20" y="-20" width="40" height="40" className="ear__hit" />
              {ear === 'right' ? <circle r="9" /> : <path d="M-8-8L8 8M8-8L-8 8" />}
            </g>
          ))}
        </g>
      ))}
    </svg>
  )
}
