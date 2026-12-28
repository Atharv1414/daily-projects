/** Turns a written dance into positions at any moment, and into the drawing its dancers leave behind. */
import { TURN, angleGap } from './moves.js'

const cache = new Map()
const TURN_ROUND_BARS = 0.6

/** Works the dance out figure by figure. Each figure starts exactly where the last one ended. */
export function perform(dance) {
  if (cache.has(dance.id)) return cache.get(dance.id)
  const { start, figures } = dance.build()
  let state = start
  let bar = 0
  const timeline = figures.map((figure) => {
    const from = state
    const parts = figure.moves.map((move) => move(from))
    const run = (t) => Object.assign({}, from, ...parts.map((part) => part(t)))
    const entry = { ...figure, from: bar, to: bar + figure.bars, before: from, run }
    state = run(1)
    bar += figure.bars
    return entry
  })
  const performance = { ids: Object.keys(start), start, end: state, bars: bar, timeline }
  cache.set(dance.id, performance)
  return performance
}

export function figureAt(performance, bar) {
  return performance.timeline.find((figure) => bar < figure.to) ?? performance.timeline.at(-1)
}

/** Where everybody is. People need a moment to turn round between figures, so facing is eased in. */
export function positionsAt(performance, bar) {
  const figure = figureAt(performance, bar)
  const t = Math.min(1, Math.max(0, (bar - figure.from) / figure.bars))
  const now = figure.run(t)
  const turning = Math.min(1, (bar - figure.from) / TURN_ROUND_BARS)
  if (turning < 1) {
    for (const id of performance.ids) {
      const { f } = figure.before[id]
      now[id] = { ...now[id], f: f + angleGap(f, now[id].f) * turning }
    }
  }
  return now
}

/** The line one dancer draws on the floor from the first bar to the last. */
export function trail(performance, id, perBar = 12) {
  const points = []
  for (let i = 0; i <= performance.bars * perBar; i++) points.push(positionsAt(performance, i / perBar)[id])
  return points
}

export function trailPath(points) {
  return points.map(({ x, y }, i) => `${i ? 'L' : 'M'}${x.toFixed(3)} ${y.toFixed(3)}`).join('')
}

const trails = new Map()

/** Every dancer's line as an SVG path, worked out once. */
export function drawing(dance) {
  if (!trails.has(dance.id)) {
    const performance = perform(dance)
    trails.set(dance.id, performance.ids.map((id) => ({ id, d: trailPath(trail(performance, id)) })))
  }
  return trails.get(dance.id)
}

const extents = new Map()

/** The furthest anybody goes in each direction. Worked out once, because the planner asks thousands of times. */
function extent(dance) {
  if (!extents.has(dance.id)) {
    const performance = perform(dance)
    let [left, right, top, bottom] = [0, 0, 0, 0]
    for (let bar = 0; bar <= performance.bars; bar += 0.25) {
      for (const { x, y } of Object.values(positionsAt(performance, bar))) {
        left = Math.min(left, x)
        right = Math.max(right, x)
        top = Math.min(top, y)
        bottom = Math.max(bottom, y)
      }
    }
    extents.set(dance.id, { left, right, top, bottom })
  }
  return extents.get(dance.id)
}

/** The floor the dance needs, in metres, with room for elbows. */
export function footprint(dance, elbows = 0.5) {
  const { left, right, top, bottom } = extent(dance)
  return { x: left - elbows, y: top - elbows, width: right - left + 2 * elbows, height: bottom - top + 2 * elbows }
}

/** The closest two people come during the dance. */
export function closest(performance, perBar = 16) {
  let best = { distance: Infinity }
  for (let i = 0; i <= performance.bars * perBar; i++) {
    const now = Object.entries(positionsAt(performance, i / perBar))
    now.forEach(([a, p], j) => {
      for (const [b, q] of now.slice(j + 1)) {
        const distance = Math.hypot(p.x - q.x, p.y - q.y)
        if (distance < best.distance) best = { distance, a, b, bar: i / perBar }
      }
    })
  }
  return best
}

/** The fastest anybody has to go, in metres a bar. A bar lasts about a second. */
export function fastest(performance, perBar = 8) {
  let best = { speed: 0 }
  let before = positionsAt(performance, 0)
  for (let i = 1; i <= performance.bars * perBar; i++) {
    const now = positionsAt(performance, i / perBar)
    for (const id of performance.ids) {
      const speed = Math.hypot(now[id].x - before[id].x, now[id].y - before[id].y) * perBar
      if (speed > best.speed) best = { speed, id, bar: i / perBar }
    }
    before = now
  }
  return best
}

export const degrees = (radians) => (radians / TURN) * 360
