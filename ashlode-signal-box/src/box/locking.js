import { HELD_BY_LOCK, LEVERS, NEEDS } from './levers.js'

/* The whole frame is one number: bit 0 is lever 1, and a 1 means pulled. */
export const ALL_BACK = 0
export const isPulled = (frame, n) => (frame & (1 << (n - 1))) !== 0
export const flip = (frame, n) => frame ^ (1 << (n - 1))
export const pulledLevers = (frame) => LEVERS.filter((l) => isPulled(frame, l.n)).map((l) => l.n)
export const frameOf = (numbers) => numbers.reduce((frame, n) => frame | (1 << (n - 1)), ALL_BACK)

/** The levers that stop this one from moving, and where each would have to be. An empty list means it is free. */
export function blockers(frame, n) {
  const found = new Map()
  const add = (other, pulled) => found.set(other, { n: other, mustBe: pulled ? 'pulled' : 'back' })

  if (n in HELD_BY_LOCK && isPulled(frame, HELD_BY_LOCK[n])) add(HELD_BY_LOCK[n], false)

  const pulling = !isPulled(frame, n)
  if (pulling && NEEDS[n]) {
    for (const other of NEEDS[n].pulled) if (!isPulled(frame, other)) add(other, true)
    for (const other of NEEDS[n].back) if (isPulled(frame, other)) add(other, false)
  }
  // The other way round: a clear signal holds everything it relied on.
  for (const [signal, needs] of Object.entries(NEEDS)) {
    if (isPulled(frame, Number(signal)) && needs[pulling ? 'back' : 'pulled'].includes(n)) add(Number(signal), false)
  }
  return [...found.values()].sort((a, b) => a.n - b.n)
}

/*
 * The same rules as `blockers`, boiled down to three masks per lever, for searches that ask thousands of times.
 * A test compares the two in every position.
 */
const MASKS = LEVERS.map(({ n }) => {
  const users = (list) => frameOf(Object.keys(NEEDS).map(Number).filter((signal) => NEEDS[signal][list].includes(n)))
  const lock = n in HELD_BY_LOCK ? frameOf([HELD_BY_LOCK[n]]) : 0
  return {
    pulled: frameOf(NEEDS[n]?.pulled ?? []),
    notWhilePulling: frameOf(NEEDS[n]?.back ?? []) | users('back') | lock,
    notWhileReturning: users('pulled') | lock,
  }
})

export function isFree(frame, n) {
  const mask = MASKS[n - 1]
  if (isPulled(frame, n)) return (frame & mask.notWhileReturning) === 0
  return (frame & mask.pulled) === mask.pulled && (frame & mask.notWhilePulling) === 0
}

/** Every position the frame can reach by legal moves, starting with all levers back. */
export function reachable() {
  const seen = new Set([ALL_BACK])
  const queue = [ALL_BACK]
  for (const frame of queue) {
    for (const { n } of LEVERS) {
      const next = flip(frame, n)
      if (!seen.has(next) && isFree(frame, n)) {
        seen.add(next)
        queue.push(next)
      }
    }
  }
  return seen
}

/**
 * The fewest moves that leave every wanted lever pulled: a breadth-first search over the frame.
 * `held` is a test for levers that a train is keeping still. Returns null if it cannot be done yet.
 */
export function plan(frame, wanted, held = () => false) {
  const goal = frameOf(wanted)
  const cameFrom = new Map([[frame, null]])
  const queue = [frame]
  for (const at of queue) {
    if ((at & goal) === goal) {
      const moves = []
      for (let step = cameFrom.get(at); step; step = cameFrom.get(step.from)) moves.unshift(step.n)
      return moves
    }
    for (const { n } of LEVERS) {
      const next = flip(at, n)
      if (!cameFrom.has(next) && isFree(at, n) && !held(n, !isPulled(at, n))) {
        cameFrom.set(next, { from: at, n })
        queue.push(next)
      }
    }
  }
  return null
}

export const encodeFrame = (frame) => pulledLevers(frame).join('-')

/** Reads a shared address. A position the locking could never allow is refused, so a link cannot show an unsafe frame. */
export function decodeFrame(text) {
  if (!text || !/^\d{1,2}(-\d{1,2})*$/.test(text)) return ALL_BACK
  const numbers = text.split('-').map(Number)
  if (numbers.some((n) => n < 1 || n > LEVERS.length)) return ALL_BACK
  const frame = frameOf(numbers)
  return plan(ALL_BACK, pulledLevers(frame)) && legal(frame) ? frame : ALL_BACK
}

/** True when every clear signal has what it needs. */
export const legal = (frame) =>
  Object.entries(NEEDS).every(
    ([signal, needs]) =>
      !isPulled(frame, Number(signal)) ||
      (needs.pulled.every((n) => isPulled(frame, n)) && needs.back.every((n) => !isPulled(frame, n))),
  )
