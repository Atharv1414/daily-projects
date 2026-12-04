// Plane geometry in metres: x is east, y is north.
const RAD = Math.PI / 180

/** Unit vector pointing along a compass bearing (degrees clockwise from north). */
export const bearing = (deg) => ({ x: Math.sin(deg * RAD), y: Math.cos(deg * RAD) })

export const add = (a, b) => ({ x: a.x + b.x, y: a.y + b.y })
export const scale = (v, k) => ({ x: v.x * k, y: v.y * k })

/** Andrew's monotone chain. Returns the hull counter-clockwise without repeating the first point. */
export function convexHull(points) {
  const pts = [...points].sort((a, b) => a.x - b.x || a.y - b.y)
  if (pts.length < 3) return pts
  const cross = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
  const lower = []
  for (const p of pts) {
    while (lower.length >= 2 && cross(lower.at(-2), lower.at(-1), p) <= 0) lower.pop()
    lower.push(p)
  }
  const upper = []
  for (const p of pts.toReversed()) {
    while (upper.length >= 2 && cross(upper.at(-2), upper.at(-1), p) <= 0) upper.pop()
    upper.push(p)
  }
  return [...lower.slice(0, -1), ...upper.slice(0, -1)]
}

/** Ray casting; points exactly on an edge may fall either way, which is fine for sampling. */
export function pointInPolygon(p, polygon) {
  let inside = false
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const a = polygon[i]
    const b = polygon[j]
    if ((a.y > p.y) !== (b.y > p.y) && p.x < ((b.x - a.x) * (p.y - a.y)) / (b.y - a.y) + a.x) inside = !inside
  }
  return inside
}

export function polygonArea(polygon) {
  let s = 0
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) s += polygon[j].x * polygon[i].y - polygon[i].x * polygon[j].y
  return Math.abs(s) / 2
}

/** Length of the shadow a vertical edge of the given height casts on flat ground. Infinite at or below the horizon. */
export function shadowLength(height, elevationDeg) {
  if (elevationDeg <= 0) return Infinity
  return height / Math.tan(elevationDeg * RAD)
}

/**
 * Shadow of a box (convex footprint, flat top at `height`) on flat ground: the hull of the footprint and the footprint
 * pushed away from the sun. Null when the sun is down.
 */
export function boxShadow(footprint, height, sun) {
  if (sun.elevation <= 0) return null
  const offset = scale(bearing(sun.azimuth + 180), Math.min(shadowLength(height, sun.elevation), 400))
  return convexHull([...footprint, ...footprint.map((p) => add(p, offset))])
}
