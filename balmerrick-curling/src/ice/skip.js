import { play, RELEASE, speedFor, worth } from './stones.js'

/* The shots worth considering, from a guard to a hard take-out. */
export const BROOMS = Array.from({ length: 23 }, (_, i) => +(-2.2 + i * 0.2).toFixed(2))
export const SPEEDS = Array.from({ length: 26 }, (_, i) => +(1.95 + i * 0.05).toFixed(2))

/** How much a decent club player varies from throw to throw: a hand's width of line, and a metre or so of weight. */
const LINE_ERROR = 0.16
const SPEED_ERROR = 0.05

/** What every shot on the grid is worth, for one turn of the handle. */
export function shotMap(stones, { turn, sweep = 0, ice }) {
  return BROOMS.map((broom) => SPEEDS.map((speed) => worth(play(stones, { broom, speed, turn, sweep }, ice).stones)))
}

/* Seven evenly spaced points of a bell curve, and how likely each is. */
const SPREAD = [-1.5, -1, -0.5, 0, 0.5, 1, 1.5].map((z) => [z, Math.exp((-z * z) / 2)])
const TOTAL = SPREAD.reduce((sum, [, w]) => sum + w, 0)

/** Throws the same shot 49 times with ordinary human error, and weighs up how it goes. */
export function chances(stones, shot, want, ice) {
  let average = 0
  let made = 0
  for (const [zl, wl] of SPREAD) {
    for (const [zs, ws] of SPREAD) {
      const result = worth(play(stones, { ...shot, broom: shot.broom + zl * LINE_ERROR, speed: shot.speed + zs * SPEED_ERROR }, ice).stones)
      const weight = (wl * ws) / (TOTAL * TOTAL)
      average += result * weight
      if (result >= want) made += weight
    }
  }
  return { average, made }
}

/**
 * The skip's call. A shot that scores three once in ten tries is a bad call, so this does not look for the
 * best result: it looks for the shot that still works when it is thrown a little wrong.
 */
export function callShot(maps, stones, want, { sweep = 0, ice } = {}) {
  const promising = []
  for (const [turn, map] of Object.entries(maps)) {
    map.forEach((row, b) => row.forEach((_, s) => {
      let good = 0
      let seen = 0
      for (let i = Math.max(0, b - 1); i <= Math.min(map.length - 1, b + 1); i++) {
        for (let j = Math.max(0, s - 1); j <= Math.min(row.length - 1, s + 1); j++) {
          seen += 1
          good += map[i][j] >= want ? 1 : 0
        }
      }
      if (good > 0) promising.push({ broom: BROOMS[b], speed: SPEEDS[s], turn, sweep, near: good / seen })
    }))
  }
  promising.sort((a, b) => b.near - a.near || a.speed - b.speed || a.broom - b.broom)
  let best = null
  const consider = (shot) => {
    const { made, average } = chances(stones, shot, want, ice)
    // The call has to work when it is thrown exactly as asked, not only when it is thrown slightly wrong.
    if (worth(play(stones, shot, ice).stones) < want) return
    if (!best || made > best.made + 1e-9) best = { ...shot, made, average }
  }
  for (const { broom, speed, turn } of promising.slice(0, 24)) consider({ broom, speed, turn, sweep })
  if (!best) return null
  // The grid is coarse, so look a little to each side of the best shot on it.
  const { broom, speed, turn } = best
  for (const db of [-0.1, 0, 0.1]) {
    for (const ds of [-0.025, 0, 0.025]) {
      if (db || ds) consider({ broom: +(broom + db).toFixed(2), speed: +(speed + ds).toFixed(3), turn, sweep })
    }
  }
  return best
}

/** Plain words for a weight, as a skip would call it. */
export function weightName(speed) {
  if (speed < speedFor(-6.4)) return 'Too light'
  if (speed < speedFor(-1.95)) return 'Guard'
  if (speed < speedFor(-0.6)) return 'Front of the rings'
  if (speed < speedFor(0.6)) return 'Draw to the middle'
  if (speed < speedFor(1.95)) return 'Back of the rings'
  if (speed < 2.5) return 'Gentle take-out'
  if (speed < 2.9) return 'Normal take-out'
  return 'Hard take-out'
}

export const RUN = -RELEASE
