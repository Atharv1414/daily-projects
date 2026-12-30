/*
 * The frame at Ashlode Junction. Colours follow British practice: red stop signals, yellow distants,
 * black points, blue point locks, brown gate locks, white spares.
 */
export const LEVERS = [
  { n: 1, kind: 'distant', name: 'Down distant', does: 'Tells the driver that every Down signal ahead is clear.' },
  { n: 2, kind: 'stop', name: 'Down home, main', does: 'Lets a train over the crossing and on towards Ashlode.' },
  { n: 3, kind: 'stop', name: 'Down home, branch', does: 'Lets a train over the crossing and off to Tern Quarry.' },
  { n: 4, kind: 'stop', name: 'Down starter', does: 'Lets a train leave for Ashlode.' },
  { n: 5, kind: 'lock', name: 'Lock on points 6', does: 'Bolts the junction points so they cannot shift under a train.' },
  { n: 6, kind: 'points', name: 'Junction points', does: 'Back: main line. Pulled: branch.' },
  { n: 7, kind: 'points', name: 'Crossover', does: 'Pulled: joins the Down line to the Up line.' },
  { n: 8, kind: 'lock', name: 'Lock on crossover 7', does: 'Bolts the crossover.' },
  { n: 9, kind: 'stop', name: 'Branch home', does: 'Lets a train off the branch and across to the Up line.' },
  { n: 10, kind: 'spare', name: 'Spare', does: 'Worked a siding until 1964. Every old frame has one of these.' },
  { n: 11, kind: 'stop', name: 'Up starter', does: 'Lets a train over the crossing and away to Merrow.' },
  { n: 12, kind: 'stop', name: 'Up home', does: 'Lets a train from Ashlode through the junction.' },
  { n: 13, kind: 'distant', name: 'Up distant', does: 'Tells the driver that every Up signal ahead is clear.' },
  { n: 14, kind: 'gates', name: 'Crossing gates', does: 'Pulled: gates shut across the road and locked.' },
]

export const lever = (n) => LEVERS[n - 1]

/*
 * What must already be true before a signal can be cleared. The same table works backwards: while the signal
 * is clear, none of these levers can be moved.
 */
export const NEEDS = {
  1: { pulled: [2, 4], back: [] },
  2: { pulled: [5, 14], back: [3, 6, 7, 9] },
  3: { pulled: [5, 6, 14], back: [2, 7, 9] },
  9: { pulled: [5, 6, 7, 8], back: [2, 3, 12] },
  11: { pulled: [14], back: [] },
  12: { pulled: [], back: [7, 9] },
  13: { pulled: [11, 12], back: [] },
}

/** A lock holds its points whichever way they lie. */
export const HELD_BY_LOCK = { 6: 5, 7: 8 }
