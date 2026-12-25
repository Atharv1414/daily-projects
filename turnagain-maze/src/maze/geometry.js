/*
 * The maze is a disc: a mound in the middle, then eight ring paths. Rings double their number of
 * cells as they grow, so paths stay about the same width. Angles run clockwise from the top.
 */
export const RINGS = [1, 8, 16, 16, 32, 32, 32, 32, 32]
export const MOUND = 1.7
export const RADIUS = MOUND + RINGS.length - 1
const OFFSETS = RINGS.map((_, r) => RINGS.slice(0, r).reduce((a, b) => a + b, 0))
export const CELLS = OFFSETS.at(-1) + RINGS.at(-1)
export const CENTRE = 0

/** Turns the disc by half an outer cell, so the way in sits exactly at the bottom. */
const TURN = -Math.PI / RINGS.at(-1)

export const cellAt = (ring, index) => OFFSETS[ring] + ((index % RINGS[ring]) + RINGS[ring]) % RINGS[ring]
export const ENTRANCE = cellAt(RINGS.length - 1, 16)

export function placeOf(cell) {
  let ring = RINGS.length - 1
  while (OFFSETS[ring] > cell) ring--
  return { ring, index: cell - OFFSETS[ring] }
}

/** Neighbouring cells in clockwise order as seen from above, starting with the one towards the mound. */
export const NEIGHBOURS = Array.from({ length: CELLS }, (_, cell) => {
  const { ring, index } = placeOf(cell)
  if (ring === 0) return Array.from({ length: RINGS[1] }, (_v, i) => cellAt(1, i))
  const grows = ring < RINGS.length - 1 ? RINGS[ring + 1] / RINGS[ring] : 0
  const outward = Array.from({ length: grows }, (_v, i) => cellAt(ring + 1, index * grows + i))
  const inward = ring === 1 ? CENTRE : cellAt(ring - 1, Math.floor((index * RINGS[ring - 1]) / RINGS[ring]))
  return [inward, cellAt(ring, index - 1), ...outward, cellAt(ring, index + 1)]
})

/** One name for the boundary between two cells, whichever way round they are given. */
export const edge = (a, b) => (a < b ? `${a}-${b}` : `${b}-${a}`)
export const cellsOf = (name) => name.split('-').map(Number)

export const EDGES = NEIGHBOURS.flatMap((list, a) => list.filter((b) => a < b).map((b) => edge(a, b)))

const angleAt = (ring, index) => (index / RINGS[ring]) * 2 * Math.PI + TURN
export const innerRadius = (ring) => (ring === 0 ? 0 : MOUND + ring - 1)

export const polar = (radius, angle) => [radius * Math.sin(angle), -radius * Math.cos(angle)]

/** Middle of a cell. */
export function pointOf(cell) {
  const { ring, index } = placeOf(cell)
  return ring === 0 ? [0, 0] : polar(innerRadius(ring) + 0.5, angleAt(ring, index + 0.5))
}

const n = (value) => Number(value.toFixed(3))
const arc = (radius, from, to) => {
  const [x1, y1] = polar(radius, from)
  const [x2, y2] = polar(radius, to)
  return `M${n(x1)} ${n(y1)}A${n(radius)} ${n(radius)} 0 0 1 ${n(x2)} ${n(y2)}`
}

/** SVG path for the hedge, or gate, that stands between two neighbouring cells. */
export function boundary(name) {
  const [a, b] = cellsOf(name)
  const p = placeOf(a)
  const q = placeOf(b)
  if (p.ring !== q.ring) return arc(innerRadius(q.ring), angleAt(q.ring, q.index), angleAt(q.ring, q.index + 1))
  // The first and last cells of a ring are neighbours too; their shared side is the first one's start.
  const index = q.index - p.index === 1 ? q.index : p.index
  const [x1, y1] = polar(innerRadius(p.ring), angleAt(p.ring, index))
  const [x2, y2] = polar(innerRadius(p.ring) + 1, angleAt(p.ring, index))
  return `M${n(x1)} ${n(y1)}L${n(x2)} ${n(y2)}`
}

/** The outside hedge, one piece per outer cell, leaving out the way in. */
export const OUTER = Array.from({ length: RINGS.at(-1) }, (_, index) => {
  const ring = RINGS.length - 1
  return { cell: cellAt(ring, index), d: arc(RADIUS, angleAt(ring, index), angleAt(ring, index + 1)) }
}).filter((piece) => piece.cell !== ENTRANCE)

/** A line through the middles of a run of cells, following the curve of each ring. */
export function routeLine(cells) {
  if (cells.length === 0) return ''
  const [x, y] = pointOf(cells[0])
  let d = `M${n(x)} ${n(y)}`
  for (let i = 1; i < cells.length; i++) {
    const from = placeOf(cells[i - 1])
    const to = placeOf(cells[i])
    const [tx, ty] = pointOf(cells[i])
    if (from.ring === to.ring) {
      const radius = innerRadius(to.ring) + 0.5
      const clockwise = (to.index - from.index + RINGS[to.ring]) % RINGS[to.ring] === 1
      d += `A${radius} ${radius} 0 0 ${clockwise ? 1 : 0} ${n(tx)} ${n(ty)}`
    } else {
      d += `L${n(tx)} ${n(ty)}`
    }
  }
  return d
}

/** Outline of one cell, for showing the ground a visitor has seen. */
export function cellShape(cell) {
  const { ring, index } = placeOf(cell)
  if (ring === 0) return `M0 ${-MOUND}A${MOUND} ${MOUND} 0 1 1 0 ${MOUND}A${MOUND} ${MOUND} 0 1 1 0 ${-MOUND}Z`
  const [from, to] = [angleAt(ring, index), angleAt(ring, index + 1)]
  const inner = innerRadius(ring)
  const [x1, y1] = polar(inner, from)
  const outer = arc(inner + 1, from, to)
  const [x2, y2] = polar(inner, to)
  return `${outer}L${n(x2)} ${n(y2)}A${n(inner)} ${n(inner)} 0 0 0 ${n(x1)} ${n(y1)}Z`
}
