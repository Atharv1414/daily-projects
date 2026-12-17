/**
 * Geometry for the tide gauge: a submission window drawn as a tide coming in. The water rises
 * with the share of places taken; when the tide is in, the window is full.
 */
export function tideLevel(received, cap) {
  if (!cap) return 0
  return Math.max(0, Math.min(1, received / cap))
}

/** An SVG path for a gentle wave whose mean height is `level` (0–1) of a w×h box. */
export function wavePath(level, w = 240, h = 320, amplitude = 6, waves = 2.5) {
  const y = h - level * h
  const steps = 48
  let d = `M 0 ${h} L 0 ${y.toFixed(1)}`
  for (let i = 0; i <= steps; i += 1) {
    const x = (i / steps) * w
    const yy = y + Math.sin((i / steps) * waves * 2 * Math.PI) * amplitude
    d += ` L ${x.toFixed(1)} ${yy.toFixed(1)}`
  }
  return `${d} L ${w} ${h} Z`
}

/** Tick marks every `step` places, labelled, for the gauge's scale. */
export function gaugeTicks(cap, step = 50) {
  const ticks = []
  for (let v = 0; v <= cap; v += step) ticks.push({ value: v, at: 1 - v / cap })
  return ticks
}

export function windowSentence(window) {
  if (!window) return ''
  if (window.state === 'open') return `${window.remaining} places left · closes in ${window.days_left} days`
  if (window.state === 'full') return 'Full: every place in this window has been taken'
  if (window.state === 'upcoming') return 'Not open yet'
  return 'Closed'
}
