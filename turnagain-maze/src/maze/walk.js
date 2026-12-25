import { CENTRE, ENTRANCE, NEIGHBOURS, pointOf } from './geometry.js'

export const isDone = (path) => path.at(-1) === CENTRE

const ARROWS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }

/**
 * Which way on each arrow key takes, as drawn on the screen. Paths curve, so two ways can point in much the same
 * direction; the best fits are dealt out first and every way on gets an arrow of its own.
 */
export function arrowsAt(ways, cell) {
  const [x, y] = pointOf(cell)
  const fits = ways[cell].flatMap((next) => {
    const [nx, ny] = pointOf(next)
    const length = Math.hypot(nx - x, ny - y)
    return Object.entries(ARROWS).map(([arrow, [ax, ay]]) => ({ arrow, next, fit: ((nx - x) * ax + (ny - y) * ay) / length }))
  })
  const taken = {}
  for (const { arrow, next } of fits.sort((a, b) => b.fit - a.fit)) {
    if (!(arrow in taken) && !Object.values(taken).includes(next)) taken[arrow] = next
  }
  return taken
}

export const towards = (ways, cell, arrow) => arrowsAt(ways, cell)[arrow] ?? null

/** Goes one step, or, when striding, keeps going until there is a choice to make or nowhere left to go. */
export function advance(ways, path, next, stride) {
  if (isDone(path) || !ways[path.at(-1)].includes(next)) return path
  const walked = [...path, next]
  while (stride && !isDone(walked)) {
    const here = walked.at(-1)
    const on = ways[here].filter((cell) => cell !== walked.at(-2))
    if (on.length !== 1 || here === ENTRANCE) break
    walked.push(on[0])
  }
  return walked
}

/** What somebody standing on the path could have seen: where they have been, and one step round each corner. */
export function seenFrom(ways, path) {
  const seen = new Set(path)
  for (const cell of path) for (const next of ways[cell]) seen.add(next)
  return seen
}

/** Where the walker is and which arrows lead on, in words. */
export function describe(ways, path) {
  const here = path.at(-1)
  if (isDone(path)) return `You have reached the mound in ${path.length - 1} steps.`
  const on = Object.keys(ARROWS).filter((arrow) => ![null, path.at(-2)].includes(towards(ways, here, arrow)))
  if (on.length === 0) return 'Dead end. The only way is back.'
  const steps = path.length - 1
  return `${steps === 1 ? '1 step' : `${steps} steps`} so far. You can go ${on.join(' or ')}.`
}

/** A walk as text for a link: which turning was taken at each step, counting clockwise. */
export const encodeWalk = (path) => path.slice(1).map((cell, i) => NEIGHBOURS[path[i]].indexOf(cell)).join('')

/** Reads a shared walk back. Returns null if it goes through a hedge, or never arrives. */
export function decodeWalk(ways, text) {
  if (!/^\d{1,4000}$/.test(text ?? '')) return null
  const path = [ENTRANCE]
  for (const digit of text) {
    const here = path.at(-1)
    const next = NEIGHBOURS[here][Number(digit)]
    if (isDone(path) || next === undefined || !ways[here].includes(next)) return null
    path.push(next)
  }
  return isDone(path) ? path : null
}
