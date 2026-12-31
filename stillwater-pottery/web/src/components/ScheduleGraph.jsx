// The firing drawn as it will happen: temperature against time, with the quartz
// inversion marked as a band you can see the programme crossing, and the cone
// bending points as lines to aim at.

import { cones, limits } from '../lib/firing.js'

const WIDTH = 760
const HEIGHT = 420
const PAD = { top: 18, right: 86, bottom: 40, left: 52 }

export default function ScheduleGraph({ assessment, coneTarget }) {
  const points = assessment.ok ? assessment.points : [{ minutes: 0, temperature: 20 }]
  const maxMinutes = Math.max(120, ...points.map((point) => point.minutes))
  const maxTemp = Math.max(1000, limits.max_peak_c)
  const plotWidth = WIDTH - PAD.left - PAD.right
  const plotHeight = HEIGHT - PAD.top - PAD.bottom

  const x = (minutes) => PAD.left + (minutes / maxMinutes) * plotWidth
  const y = (temperature) => PAD.top + plotHeight - (temperature / maxTemp) * plotHeight

  const path = points.map((point, index) => `${index === 0 ? 'M' : 'L'}${x(point.minutes).toFixed(1)},${y(point.temperature).toFixed(1)}`).join(' ')
  const [inversionLow, inversionHigh] = limits.quartz_inversion_c
  const hours = []
  for (let hour = 0; hour <= maxMinutes / 60; hour += Math.ceil(maxMinutes / 60 / 8)) {
    hours.push(hour)
  }

  // Ten cone lines in 360 pixels would print on top of each other, so a label is
  // drawn only where there is room for it — and always for the cone being aimed at.
  let lastLabel = -Infinity
  const labelled = new Set()
  for (const cone of [...cones].reverse()) {
    const position = y(cone.temperature_c)
    if (cone.cone === coneTarget || Math.abs(position - lastLabel) > 15) {
      labelled.add(cone.cone)
      lastLabel = position
    }
  }

  const reached = assessment.ok ? assessment.coneReached : null
  const summary = assessment.ok
    ? `Temperature against time. The programme peaks at ${assessment.peakC} degrees after ${assessment.totalHours} hours and reaches ${reached ? `cone ${reached}` : 'no cone at all'}.`
    : 'The programme cannot be drawn until the segments make sense.'

  return (
    <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={summary}>
      <rect
        x={PAD.left}
        y={y(inversionHigh)}
        width={plotWidth}
        height={y(inversionLow) - y(inversionHigh)}
        fill="var(--ember)"
        opacity="0.14"
      />
      <text x={PAD.left + 6} y={y(inversionHigh) - 5} fontSize="11" fill="var(--ember)">
        quartz inversion {inversionLow}–{inversionHigh} °C
      </text>

      {cones.map((cone) => (
        <g key={cone.cone}>
          <line
            x1={PAD.left}
            x2={WIDTH - PAD.right}
            y1={y(cone.temperature_c)}
            y2={y(cone.temperature_c)}
            stroke={cone.cone === coneTarget ? 'var(--celadon)' : 'var(--line)'}
            strokeWidth={cone.cone === coneTarget ? 2 : 1}
            strokeDasharray={cone.cone === coneTarget ? '' : '3 5'}
          />
          {labelled.has(cone.cone) && (
            <text
              x={WIDTH - PAD.right + 6}
              y={y(cone.temperature_c) + 4}
              fontSize="12"
              fontWeight={cone.cone === coneTarget ? 600 : 400}
              fill={cone.cone === coneTarget ? 'var(--celadon)' : 'var(--ink-soft)'}
            >
              cone {cone.cone}
            </text>
          )}
        </g>
      ))}

      <line x1={PAD.left} x2={PAD.left} y1={PAD.top} y2={PAD.top + plotHeight} stroke="var(--line-strong)" />
      <line
        x1={PAD.left}
        x2={WIDTH - PAD.right}
        y1={PAD.top + plotHeight}
        y2={PAD.top + plotHeight}
        stroke="var(--line-strong)"
      />
      {hours.map((hour) => (
        <text key={hour} x={x(hour * 60)} y={HEIGHT - 16} fontSize="11" fill="var(--ink-soft)" textAnchor="middle">
          {hour}h
        </text>
      ))}
      {[200, 600, 1000, 1200].map((temperature) => (
        <text key={temperature} x={PAD.left - 8} y={y(temperature) + 4} fontSize="11" fill="var(--ink-soft)" textAnchor="end">
          {temperature}
        </text>
      ))}

      <path d={path} fill="none" stroke="var(--kiln)" strokeWidth="3" strokeLinejoin="round" />
      {points.map((point, index) => (
        <circle
          key={`${point.minutes}-${point.temperature}-${index}`}
          cx={x(point.minutes)}
          cy={y(point.temperature)}
          r="3.5"
          fill="var(--kiln)"
        />
      ))}
    </svg>
  )
}
