import { add, bearing, boxShadow, pointInPolygon, scale } from './geometry.js'
import { solarPosition, ukTime } from './sun.js'

export const SETBACK = 6
const SIDE_GAP = 1
const NEIGHBOUR = { w: 10, d: 7, h: 7.0 }
const FENCE = 1.8
const HEDGE = 2.2

/** Turns a design variant into boxes in plot coordinates; `turned` swaps the axes so the gable faces the lane. */
export function designBoxes(variant, turned) {
  if (!turned) return variant.boxes.map((b) => ({ ...b }))
  const minU = Math.min(...variant.boxes.map((b) => b.u))
  return variant.boxes.map((b) => ({ u: b.v, v: b.u - minU, w: b.d, d: b.w, h: b.h }))
}

/** Width across the plot and depth into it that a design occupies. */
export function extent(boxes) {
  const u0 = Math.min(...boxes.map((b) => b.u))
  const u1 = Math.max(...boxes.map((b) => b.u + b.w))
  const v0 = Math.min(...boxes.map((b) => b.v))
  const v1 = Math.max(...boxes.map((b) => b.v + b.d))
  return { u0, u1, v0, v1, width: u1 - u0, depth: v1 - v0 }
}

/** Whether a design fits the plot with the design code's 1 m side gaps and a garden at least 10 m deep. */
export function fits(plot, boxes) {
  const e = extent(boxes)
  if (e.width > plot.width - 2 * SIDE_GAP) return { ok: false, reason: `Needs a ${(e.width + 2 * SIDE_GAP).toFixed(1)} m frontage; this plot has ${plot.width} m.` }
  if (SETBACK + e.depth + 10 > plot.depth) return { ok: false, reason: 'Leaves less than 10 m of rear garden.' }
  return { ok: true, reason: '' }
}

/**
 * Builds the shadow-study scene in world metres (x east, y north) with the middle of the plot frontage at the origin:
 * the house, the neighbours' future houses, fences, the rear hedge, and a 1 m grid of sample points over the garden.
 */
export function buildScene(plot, variant, turned, neighbours) {
  const across = bearing(plot.gardenBearing + 90)
  const back = bearing(plot.gardenBearing)
  const world = (u, v) => add(scale(across, u), scale(back, v))
  const rect = (u, v, w, d) => [world(u, v), world(u + w, v), world(u + w, v + d), world(u, v + d)]

  const raw = designBoxes(variant, turned)
  const e = extent(raw)
  const shift = -(e.u0 + e.u1) / 2
  const house = raw.map((b) => ({ ...b, u: b.u + shift, v: b.v + SETBACK }))
  const half = plot.width / 2
  const boxes = house.map((b) => ({ kind: 'house', height: b.h, footprint: rect(b.u, b.v, b.w, b.d), local: b }))

  for (const n of neighbours) {
    const side = n.id < plot.id ? -1 : 1
    const centre = side * (half + 1 + n.width / 2)
    boxes.push({ kind: 'neighbour', height: NEIGHBOUR.h, footprint: rect(centre - NEIGHBOUR.w / 2, SETBACK, NEIGHBOUR.w, NEIGHBOUR.d) })
  }

  const rear = SETBACK + e.depth
  boxes.push({ kind: 'fence', height: FENCE, footprint: rect(-half, rear, 0.1, plot.depth - rear) })
  boxes.push({ kind: 'fence', height: FENCE, footprint: rect(half - 0.1, rear, 0.1, plot.depth - rear) })
  boxes.push({ kind: 'hedge', height: HEDGE, footprint: rect(-half, plot.depth - 0.8, plot.width, 0.8) })

  // The terrace is the strip within 4 m of the back of the house, where people actually sit.
  const houseRearAt = (u) => Math.max(SETBACK, ...house.filter((b) => u >= b.u && u <= b.u + b.w).map((b) => b.v + b.d))
  const samples = []
  for (let v = SETBACK + 0.5; v < plot.depth - 0.8; v += 1) {
    for (let u = -half + 0.5; u < half; u += 1) {
      const local = { u, v }
      const inHouse = house.some((b) => u >= b.u && u <= b.u + b.w && v >= b.v && v <= b.v + b.d)
      const behind = v > houseRearAt(u)
      if (!inHouse && behind) samples.push({ ...world(u, v), local, terrace: v - houseRearAt(u) <= 4 })
    }
  }

  return {
    plot: rect(-half, 0, plot.width, plot.depth),
    garden: rect(-half, rear, plot.width, plot.depth - rear),
    boxes,
    samples,
    world,
  }
}

export function shadowsAt(scene, sun) {
  return scene.boxes.map((b) => ({ kind: b.kind, polygon: boxShadow(b.footprint, b.height, sun) })).filter((s) => s.polygon)
}

/** Which garden sample points are in direct sun. */
export function litMask(scene, sun) {
  if (sun.elevation <= 0) return scene.samples.map(() => false)
  const shadows = shadowsAt(scene, sun).map((s) => s.polygon)
  return scene.samples.map((p) => !shadows.some((poly) => pointInPolygon(p, poly)))
}

/**
 * Sun over one day in 10-minute steps: the share of the garden lit at each step, average hours of sun across the
 * garden, and hours of sun at every sample point.
 */
export function dayProfile(scene, site, year, month, day, step = 10) {
  const hours = new Float64Array(scene.samples.length)
  const timeline = []
  for (let minute = 0; minute < 1440; minute += step) {
    const sun = solarPosition(ukTime(year, month, day, minute + step / 2), site.lat, site.lon)
    const mask = litMask(scene, sun)
    let lit = 0
    mask.forEach((on, i) => {
      if (on) {
        hours[i] += step / 60
        lit += 1
      }
    })
    timeline.push({ minute, elevation: sun.elevation, lit: scene.samples.length ? lit / scene.samples.length : 0 })
  }
  const all = Array.from(hours)
  const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0)
  const terrace = all.filter((_, i) => scene.samples[i].terrace)
  return { timeline, hours: all, meanHours: mean(all), terraceHours: mean(terrace) }
}

/**
 * The BRE "Site layout planning for daylight and sunlight" garden test: at least half of a garden should get two
 * or more hours of sun on 21 March. Planners across England use it to judge new layouts.
 */
export function breGardenTest(scene, site, year = 2027) {
  const { hours } = dayProfile(scene, site, year, 3, 21, 10)
  const share = hours.length ? hours.filter((h) => h >= 2).length / hours.length : 0
  return { share, passes: share >= 0.5 }
}
