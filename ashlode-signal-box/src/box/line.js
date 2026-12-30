/*
 * The track, in the units of the diagram (1000 wide). Merrow is to the left and Ashlode to the right.
 * British trains keep left, so the Down line (to Ashlode) is drawn above the Up line.
 */
export const DOWN = 130
export const UP = 196
export const BRANCH = 62
export const CROSSING = 250
const POINTS_6 = 600
const BRANCH_JOINS = 706
const CROSS_DOWN = 530
const CROSS_UP = 430
const OFF = 150 // how far trains start and finish beyond the edge

const route = (points) => {
  let at = 0
  const legs = points.slice(1).map(([x, y], i) => {
    const [x0, y0] = points[i]
    const length = Math.hypot(x - x0, y - y0)
    const leg = { x0, y0, dx: (x - x0) / length, dy: (y - y0) / length, from: at, length }
    at += length
    return leg
  })
  return { legs, length: at }
}

/** How far along a route a place is, given its x. Routes never double back, so x is enough. */
const along = ({ legs }, x) => {
  const leg = legs.find((l) => (l.dx > 0 ? x <= l.x0 + l.dx * l.length : x >= l.x0 + l.dx * l.length)) ?? legs.at(-1)
  return leg.from + (x - leg.x0) / leg.dx
}

export function placeOn({ legs, length }, distance) {
  const d = Math.min(Math.max(distance, 0), length)
  const leg = legs.findLast((l) => l.from <= d)
  return { x: leg.x0 + leg.dx * (d - leg.from), y: leg.y0 + leg.dy * (d - leg.from), angle: (Math.atan2(leg.dy, leg.dx) * 180) / Math.PI }
}

const downMain = route([[-OFF, DOWN], [1000 + OFF, DOWN]])
const downBranch = route([[-OFF, DOWN], [POINTS_6, DOWN], [BRANCH_JOINS, BRANCH], [1000 + OFF, BRANCH]])
const upMain = route([[1000 + OFF, UP], [-OFF, UP]])
const upBranch = route([[1000 + OFF, BRANCH], [BRANCH_JOINS, BRANCH], [POINTS_6, DOWN], [CROSS_DOWN, DOWN], [CROSS_UP, UP], [-OFF, UP]])

export const SIGNALS = {
  1: { x: 48, line: DOWN },
  2: { x: 168, line: DOWN },
  3: { x: 168, line: DOWN },
  4: { x: 880, line: DOWN },
  9: { x: 770, line: BRANCH },
  11: { x: 322, line: UP },
  12: { x: 660, line: UP },
  13: { x: 930, line: UP },
}

/*
 * What a train keeps still while it is on the move. Each entry runs from the moment the front passes `from` until the
 * back is past `to`. `pull` entries stop a signal being cleared again; the others stop a lever moving at all.
 */
const make = (geometry, stops, distant, holds) => ({
  ...geometry,
  distant,
  stops: stops.map((n) => ({ n, at: along(geometry, SIGNALS[n].x) })),
  holds: holds.map(({ from, to, ...rest }) => ({
    ...rest,
    from: from === undefined ? 0 : along(geometry, from),
    to: to === undefined ? geometry.length : along(geometry, to),
  })),
})
const at = (n) => SIGNALS[n].x

export const ROUTES = {
  downMain: make(downMain, [2, 4], 1, [
    { levers: [14], from: at(2), to: CROSSING + 14, why: 'the train is not clear of the crossing' },
    { levers: [5, 7], from: at(2), to: POINTS_6 + 8, why: 'the train is on the junction' },
    { levers: [2, 3], pull: true, from: at(2), to: at(4), why: 'there is still a train ahead' },
    { levers: [4], pull: true, from: at(4), why: 'the last train is not clear' },
  ]),
  downBranch: make(downBranch, [3], null, [
    { levers: [14], from: at(3), to: CROSSING + 14, why: 'the train is not clear of the crossing' },
    { levers: [5, 7], from: at(3), to: BRANCH_JOINS, why: 'the train is on the junction' },
    { levers: [2, 3, 9], pull: true, from: at(3), why: 'the train has the branch staff' },
  ]),
  upMain: make(upMain, [12, 11], 13, [
    { levers: [7], from: at(12), to: CROSS_UP - 8, why: 'the train is on the junction' },
    { levers: [9, 12], pull: true, from: at(12), to: at(11), why: 'there is still a train ahead' },
    { levers: [14], from: at(11), to: CROSSING - 14, why: 'the train is not clear of the crossing' },
    { levers: [11], pull: true, from: at(11), why: 'the last train is not clear' },
  ]),
  upBranch: make(upBranch, [9, 11], null, [
    { levers: [3], pull: true, to: POINTS_6 - 8, why: 'the train coming off the branch has the staff' },
    { levers: [5, 8], from: at(9), to: CROSS_UP - 8, why: 'the train is on the junction' },
    { levers: [9, 12], pull: true, from: at(9), to: at(11), why: 'there is still a train ahead' },
    { levers: [14], from: at(11), to: CROSSING - 14, why: 'the train is not clear of the crossing' },
    { levers: [11], pull: true, from: at(11), why: 'the last train is not clear' },
  ]),
}

export const TRACKS = [
  { id: 'down', d: `M0 ${DOWN}H1000` },
  { id: 'up', d: `M0 ${UP}H1000` },
  { id: 'branch', d: `M${POINTS_6} ${DOWN}L${BRANCH_JOINS} ${BRANCH}H1000` },
  { id: 'crossover', d: `M${CROSS_DOWN} ${DOWN}L${CROSS_UP} ${UP}` },
]

/** The piece of line each set of points joins up, so the diagram can show which way the road is set. */
export const SET_ROADS = {
  6: { back: `M${POINTS_6 - 26} ${DOWN}H${POINTS_6 + 46}`, pulled: `M${POINTS_6 - 26} ${DOWN}H${POINTS_6}L${POINTS_6 + 40} ${DOWN - 25.7}` },
  7: { back: `M${CROSS_DOWN - 40} ${DOWN}H${CROSS_DOWN + 22}M${CROSS_UP - 22} ${UP}H${CROSS_UP + 40}`, pulled: `M${CROSS_DOWN + 22} ${DOWN}H${CROSS_DOWN}L${CROSS_UP} ${UP}H${CROSS_UP - 22}` },
}
