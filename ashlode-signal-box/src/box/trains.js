import { ROUTES } from './line.js'
import { ALL_BACK, blockers, flip, isPulled, plan } from './locking.js'

export const TRAIN_LENGTH = 104
const FULL = 95 // diagram units a second
const CAUTION = 55

export const SERVICES = {
  downMain: { from: 'Merrow', to: 'Ashlode', wants: [2, 4], quicker: 1 },
  downBranch: { from: 'Merrow', to: 'Tern Quarry', wants: [3] },
  upMain: { from: 'Ashlode', to: 'Merrow', wants: [12, 11], quicker: 13 },
  upBranch: { from: 'Tern Quarry', to: 'Merrow', wants: [9, 11] },
}

/* `spent` marks signals a train has just passed. The arm drops back to danger, and the lever must go back before it can be pulled again. */
export const newBox = (frame = ALL_BACK) => ({ frame, spent: 0, trains: [], queue: [], moves: 0, clock: 0, waited: 0, roadShut: 0, nextId: 1, gone: [] })

const rear = (train) => train.at - TRAIN_LENGTH

/** Why a train will not let this lever move, or null. */
export function heldByTrain(box, n, pulling = !isPulled(box.frame, n)) {
  for (const train of box.trains) {
    for (const hold of ROUTES[train.route].holds) {
      if (hold.levers.includes(n) && train.at > hold.from && rear(train) < hold.to && (pulling || !hold.pull)) return hold.why
    }
  }
  return null
}

export const isClear = (box, n) => isPulled(box.frame, n) && (box.spent & (1 << (n - 1))) === 0

/** A distant is only clear when every stop signal it speaks for is clear. */
export function armIsOff(box, n) {
  if (n === 1) return isClear(box, 1) && isClear(box, 2) && isClear(box, 4)
  if (n === 13) return isClear(box, 13) && isClear(box, 11) && isClear(box, 12)
  return isClear(box, n)
}

/** Tries to move a lever. The answer says what happened, so the page can explain a refusal. */
export function work(box, n) {
  const held = heldByTrain(box, n)
  const by = blockers(box.frame, n)
  if (held || by.length > 0) return { box, moved: false, held, by }
  const frame = flip(box.frame, n)
  const spent = isPulled(frame, n) ? box.spent : box.spent & ~(1 << (n - 1))
  return { box: { ...box, frame, spent, moves: box.moves + 1 }, moved: true, held: null, by: [] }
}

const sameWayIn = { downMain: 'down', downBranch: 'down', upMain: 'up', upBranch: 'branch' }

/** Block working: nothing comes on until the train ahead is wholly past its first stop signal. Until then it waits at the next box. */
function canEnter(box, route) {
  const wayIn = sameWayIn[route]
  if (box.trains.some((t) => sameWayIn[t.route] === wayIn && rear(t) < ROUTES[t.route].stops[0].at)) return false
  return !(route === 'upBranch' && box.trains.some((t) => t.route === 'downBranch' || t.route === 'upBranch'))
}

export const offer = (box, route, label = '') => admit({ ...box, queue: [...box.queue, { id: box.nextId, route, label }], nextId: box.nextId + 1 })

function admit(box) {
  let next = box
  for (const waiting of box.queue) {
    if (canEnter(next, waiting.route)) {
      next = { ...next, queue: next.queue.filter((q) => q !== waiting), trains: [...next.trains, { ...waiting, at: 1, waited: 0, stoppedAt: null }] }
    }
  }
  return next
}

/** Moves every train on by `dt` seconds. Pure, so the tests can run hours of traffic in a moment. */
export function tick(box, dt) {
  let { spent } = box
  let waited = box.waited
  const gone = [...box.gone]
  const trains = []
  for (const train of box.trains) {
    const route = ROUTES[train.route]
    const nextStop = route.stops.find((s) => s.at > train.at - 0.001 && !train.passed?.includes(s.n))
    const speed = route.distant && train.at < route.stops[0].at && !armIsOff({ ...box, spent }, route.distant) ? CAUTION : FULL
    let at = train.at + speed * dt
    let { passed = [] } = train
    let stoppedAt = null
    if (nextStop && at >= nextStop.at - 8) {
      if (isClear({ ...box, spent }, nextStop.n)) {
        if (at > nextStop.at) {
          passed = [...passed, nextStop.n]
          spent |= 1 << (nextStop.n - 1)
        }
      } else {
        at = Math.max(train.at, nextStop.at - 8)
        stoppedAt = nextStop.n
        waited += dt
      }
    }
    const moved = { ...train, at, passed, stoppedAt, waited: train.waited + (stoppedAt ? dt : 0) }
    if (rear(moved) >= route.length - TRAIN_LENGTH / 2) gone.push({ id: train.id, route: train.route, label: train.label, waited: moved.waited })
    else trains.push(moved)
  }
  return admit({
    ...box,
    spent,
    waited,
    gone,
    trains,
    clock: box.clock + dt,
    roadShut: box.roadShut + (isPulled(box.frame, 14) ? dt : 0),
  })
}

/** The next lever to move for a route, or null when a train must clear first. `[]` means the road is set. */
export function advise(box, route) {
  const { wants } = SERVICES[route]
  const stale = wants.find((n) => isPulled(box.frame, n) && !isClear(box, n))
  if (stale) {
    // The signal has been used. Everything that relies on it goes back first.
    const [first] = blockers(box.frame, stale)
    return [first ? first.n : stale]
  }
  return plan(box.frame, wants, (n, pulling) => heldByTrain(box, n, pulling) !== null)
}
