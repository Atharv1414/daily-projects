import { cellsOf } from './geometry.js'
import { GATES, PASSAGES } from './planting.js'
import { randomFrom, shuffled } from './random.js'
import { joined, randomWalkSteps, rightHandRoute, shortestRoute, waysFrom } from './solve.js'

export const LEVELS = [
  { level: 1, name: 'Gentle', line: 'Good for small legs and first visits.' },
  { level: 2, name: 'Easy-going', line: 'A few wrong turns, none of them long.' },
  { level: 3, name: 'Puzzling', line: 'You will pass the same bench twice.' },
  { level: 4, name: 'Stiff', line: 'Bring somebody you can argue with.' },
  { level: 5, name: 'Turnagain', line: 'As hard as the keeper can make it.' },
]

/** Longest shortest-route, in steps, that still counts as each level. Set from a year of simulated days. */
const LIMITS = [32, 40, 50, 62]
export const levelOf = (steps) => LEVELS[LIMITS.filter((limit) => steps > limit).length]

/** What the keeper aims for, Sunday first. Midweek is for schools and toddlers, Sunday for the regulars. */
const AIM = [66, 45, 45, 28, 36, 45, 56]
const TRIES = 14

const ALL_OPEN = waysFrom(PASSAGES)

/**
 * Shuts gates in the given order, skipping any that would cut somewhere off, until enough are shut. If the two sides
 * of a gate are still joined some other way, then so is everything else, so that is all that has to be checked.
 */
export function shutGates(order, wanted) {
  const open = new Set(PASSAGES)
  const ways = [...ALL_OPEN]
  const shut = []
  for (const name of order) {
    if (shut.length === wanted) break
    const [a, b] = cellsOf(name)
    const before = [ways[a], ways[b]]
    ways[a] = ways[a].filter((cell) => cell !== b)
    ways[b] = ways[b].filter((cell) => cell !== a)
    if (joined(ways, a, b)) {
      open.delete(name)
      shut.push(name)
    } else {
      ;[ways[a], ways[b]] = before
    }
  }
  return { open, shut, ways }
}

const days = new Map()

/** The maze on a date (YYYY-MM-DD): which gates are shut, and what that does to the walk. */
export function mazeOn(date) {
  if (days.has(date)) return days.get(date)
  const random = randomFrom(`gates ${date}`)
  const aim = AIM[new Date(`${date}T12:00:00Z`).getUTCDay()]
  let best = null
  for (let i = 0; i < TRIES; i++) {
    const layout = shutGates(shuffled(GATES, random), 8 + Math.floor(random() * 14))
    const route = shortestRoute(layout.ways)
    const miss = Math.abs(route.length - 1 - aim)
    if (!best || miss < best.miss) best = { ...layout, route, miss }
  }
  const { open, shut, ways, route } = best
  const steps = route.length - 1
  const maze = {
    date,
    open,
    shut: new Set(shut),
    ways,
    route,
    steps,
    choices: route.slice(0, -1).filter((cell) => ways[cell].length > 2).length,
    level: levelOf(steps),
    rightHand: rightHandRoute(ways),
    // Slow to work out and only shown for one day at a time, so it waits until it is asked for.
    get randomSteps() {
      const value = Math.round(randomWalkSteps(ways))
      Object.defineProperty(this, 'randomSteps', { value })
      return value
    },
  }
  days.set(date, maze)
  return maze
}
