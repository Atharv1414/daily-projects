/*
 * The hedges, which never move. Planted once from a fixed seed: first a maze with exactly one way between
 * any two places, then extra gaps that make loops. Some gaps hold a gate; the rest are always open.
 */
import { CELLS, CENTRE, EDGES, ENTRANCE, NEIGHBOURS, cellsOf, edge, placeOf } from './geometry.js'
import { randomFrom, shuffled } from './random.js'
import { distancesFrom, everywhereReachable, waysFrom } from './solve.js'

const SEED = 'turnagain-1987'
const EXTRA_GAPS = 24
export const GATE_COUNT = 26

/** Where a path forks outwards both ways at once, arrow keys could not tell the two apart. Keep one planted. */
function wouldFork(open, a, b) {
  const [inner, outer] = placeOf(a).ring < placeOf(b).ring ? [a, b] : [b, a]
  if (inner === CENTRE || placeOf(inner).ring === placeOf(outer).ring) return false
  return NEIGHBOURS[inner].some((c) => c !== outer && placeOf(c).ring > placeOf(inner).ring && open.has(edge(inner, c)))
}

function plant() {
  const random = randomFrom(SEED)
  const open = new Set()

  const seen = new Set([ENTRANCE])
  const stack = [ENTRANCE]
  while (stack.length > 0) {
    const cell = stack.at(-1)
    const next = shuffled(NEIGHBOURS[cell], random).find((c) => c !== CENTRE && !seen.has(c) && !wouldFork(open, cell, c))
    if (next === undefined) {
      stack.pop()
    } else {
      seen.add(next)
      open.add(edge(cell, next))
      stack.push(next)
    }
  }
  if (seen.size !== CELLS - 1) throw new Error('The planting left somewhere unreachable')

  // Two ways up to the mound, on opposite sides.
  const mound = [edge(CENTRE, 2), edge(CENTRE, 6)]
  mound.forEach((name) => open.add(name))

  // Gaps that join places a long walk apart make the choices that matter.
  const gaps = []
  for (const name of shuffled(EDGES, random)) {
    if (gaps.length === EXTRA_GAPS) break
    const [a, b] = cellsOf(name)
    if (open.has(name) || a === CENTRE || wouldFork(open, a, b)) continue
    if (distancesFrom(waysFrom(open), a)[b] < 12) continue
    open.add(name)
    gaps.push(name)
  }

  // Gates go on the mound and the gaps, then on other places that are not the only way through.
  const gates = [...mound, ...gaps].slice(0, GATE_COUNT)
  for (const name of shuffled([...open], random)) {
    if (gates.length >= GATE_COUNT) break
    if (gates.includes(name)) continue
    const without = new Set(open)
    without.delete(name)
    if (everywhereReachable(waysFrom(without))) gates.push(name)
  }
  return { open, gates }
}

const planted = plant()

/** Every boundary with no hedge on it, gates included. */
export const PASSAGES = planted.open
/** Boundaries that hold a gate. Gate 1 is the first. */
export const GATES = planted.gates
/** Boundaries that are hedge all year round. */
export const HEDGES = EDGES.filter((name) => !PASSAGES.has(name))
