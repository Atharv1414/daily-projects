/*
 * A curling stone on ice, in metres and seconds.
 *
 * x runs along the sheet: 0 is the middle of the far rings (the tee) and stones arrive from negative x.
 * y runs across it: 0 is the centre line, and positive is to the thrower's right.
 */
export const RADIUS = 0.1455
export const RINGS = [1.829, 1.219, 0.61, 0.152]
export const HOG = -6.401
export const RELEASE = HOG - 21.945
export const BACK = 1.829
export const SIDE = 2.375
export const STEP = 0.02

/* Chosen so that a stone that stops on the tee takes 14 seconds from one hog line to the other and bends about 1.3 m. */
export const FRICTION = 0.08
export const CURL = 0.0074
export const SWEPT_FRICTION = 0.9
export const SWEPT_CURL = 0.55
const BOUNCE = 0.9

export const TURNS = { in: 1, out: -1 }

/** How fast a stone has to leave the hand to stop this far past the tee, if nothing touches it. */
export const speedFor = (distance, friction = FRICTION) => Math.sqrt(2 * friction * (distance - RELEASE))
export const restingPlace = (speed, friction = FRICTION) => RELEASE + (speed * speed) / (2 * friction)

/** The number a club player would read off the stopwatch: seconds from hog line to hog line, or null if it never gets there. */
export function hogToHog(speed, friction = FRICTION) {
  const end = speed * speed - 2 * friction * (HOG - RELEASE)
  return end < 0 ? null : (speed - Math.sqrt(end)) / friction
}

/**
 * Sets up a throw. `broom` is where the skip holds the brush on the tee line, `speed` is in metres a second,
 * and `sweep` is how many metres of the run are left when the sweepers start (0 for no sweeping).
 */
export function throwStone(stones, { broom, speed, turn, sweep = 0, side = 'red' }, ice = {}) {
  const angle = Math.atan2(broom, -RELEASE)
  return {
    time: 0,
    ice: { friction: FRICTION, curl: CURL, ...ice },
    sweepFrom: sweep > 0 ? -sweep : Infinity,
    stones: [
      ...stones.map((s) => ({ ...s, vx: 0, vy: 0, spin: 0, out: false })),
      { id: 'thrown', side, x: RELEASE, y: 0, vx: speed * Math.cos(angle), vy: speed * Math.sin(angle), spin: TURNS[turn], out: false },
    ],
    hits: [],
    done: false,
  }
}

const moving = (s) => s.vx !== 0 || s.vy !== 0
export const thrown = (world) => world.stones[world.stones.length - 1]
export const isSwept = (world) => {
  const s = thrown(world)
  return moving(s) && !s.out && s.spin !== 0 && s.x >= world.sweepFrom
}

/** Moves the world on by one step. It changes `world` in place, because the shot map does this millions of times. */
export function advance(world) {
  const { stones, ice } = world
  const swept = isSwept(world)
  let anything = false
  for (const s of stones) {
    if (s.out || !moving(s)) continue
    const brushed = swept && s.id === 'thrown'
    const slow = ice.friction * (brushed ? SWEPT_FRICTION : 1) * STEP
    const speed = Math.hypot(s.vx, s.vy)
    if (speed <= slow) {
      s.vx = 0
      s.vy = 0
      continue
    }
    // The bend is a small steady push at right angles to travel, so it shows most when the stone is slow.
    const bend = (s.spin * ice.curl * (brushed ? SWEPT_CURL : 1) * STEP) / speed
    const keep = (speed - slow) / speed
    const vx = (s.vx - s.vy * bend) * keep
    const vy = (s.vy + s.vx * bend) * keep
    s.x += ((s.vx + vx) / 2) * STEP
    s.y += ((s.vy + vy) / 2) * STEP
    s.vx = vx
    s.vy = vy
    anything = true
  }
  if (anything) collide(world)
  for (const s of stones) {
    if (s.out) continue
    const gone = Math.abs(s.y) + RADIUS > SIDE || s.x - RADIUS > BACK
    const short = !moving(s) && s.x - RADIUS <= HOG && s.id === 'thrown'
    if (gone || short) {
      s.out = true
      s.vx = 0
      s.vy = 0
    }
  }
  world.time += STEP
  world.done = !stones.some((s) => !s.out && moving(s))
  return world
}

function collide(world) {
  const { stones } = world
  for (let i = 0; i < stones.length; i++) {
    for (let j = i + 1; j < stones.length; j++) {
      const a = stones[i]
      const b = stones[j]
      if (a.out || b.out || (!moving(a) && !moving(b))) continue
      const dx = b.x - a.x
      const dy = b.y - a.y
      const apart = Math.hypot(dx, dy)
      if (apart >= 2 * RADIUS || apart === 0) continue
      const nx = dx / apart
      const ny = dy / apart
      const closing = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny
      const push = (2 * RADIUS - apart) / 2
      a.x -= nx * push
      a.y -= ny * push
      b.x += nx * push
      b.y += ny * push
      if (closing <= 0) continue
      const swap = ((1 + BOUNCE) / 2) * closing
      a.vx -= swap * nx
      a.vy -= swap * ny
      b.vx += swap * nx
      b.vy += swap * ny
      a.spin = 0
      b.spin = 0
      world.hits.push({ time: world.time, a: a.id, b: b.id, force: closing })
    }
  }
}

/** Plays a throw to the end. */
export function play(stones, shot, ice) {
  const world = throwStone(stones, shot, ice)
  while (!world.done) advance(world)
  return world
}

/** The line the thrown stone takes, as points, for drawing. */
export function trace(stones, shot, ice, every = 10) {
  const world = throwStone(stones, shot, ice)
  const points = [[RELEASE, 0]]
  for (let n = 1; !world.done; n++) {
    advance(world)
    const s = thrown(world)
    if (n % every === 0 || world.done) points.push([s.x, s.y])
  }
  return { points, world }
}

const fromTee = (s) => Math.hypot(s.x, s.y)
export const inHouse = (s) => !s.out && fromTee(s) <= RINGS[0] + RADIUS

/** Curling scoring: only the side with the closest stone scores, one for each stone closer than the other side's best. */
export function score(stones) {
  const counting = stones.filter(inHouse).sort((a, b) => fromTee(a) - fromTee(b))
  if (counting.length === 0) return { side: null, points: 0, scoring: [] }
  const { side } = counting[0]
  const other = counting.findIndex((s) => s.side !== side)
  const scoring = other < 0 ? counting : counting.slice(0, other)
  return { side, points: scoring.length, scoring: scoring.map((s) => s.id) }
}

/** The same result as one number: what it is worth to the side throwing last. */
export function worth(stones, side = 'red') {
  const result = score(stones)
  return result.side === null ? 0 : result.side === side ? result.points : -result.points
}
