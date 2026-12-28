/**
 * The vocabulary of the dance floor. A move takes the positions at its start and returns a function
 * of time, from 0 to 1, giving where its dancers are and which way they face.
 *
 * Distances are metres and angles are radians. The floor is seen from above with y pointing down
 * the hall, so a growing angle is clockwise.
 */
export const TURN = Math.PI * 2

const clamp = (t) => Math.min(1, Math.max(0, t))
const smooth = (t) => clamp(t) ** 2 * (3 - 2 * clamp(t))
const mix = (a, b, w) => a + (b - a) * w

/** Steady walking with a soft start and stop. People do not accelerate for a whole phrase. */
export function glide(t, soft = 0.12) {
  const top = 1 / (1 - soft)
  if (t < soft) return (top * t * t) / (2 * soft)
  if (t > 1 - soft) return 1 - (top * (1 - t) ** 2) / (2 * soft)
  return top * (t - soft / 2)
}

/** Up, along and down again: how far a dancer is into a temporary shape such as a star. */
export function bump(t, edge = 0.2) {
  return Math.min(smooth(t / edge), smooth((1 - t) / edge))
}

/** The shortest way from one angle to another. */
export function angleGap(from, to) {
  return ((((to - from + Math.PI) % TURN) + TURN) % TURN) - Math.PI
}

export function middle(state, ids) {
  const sum = ids.reduce((s, id) => ({ x: s.x + state[id].x, y: s.y + state[id].y }), { x: 0, y: 0 })
  return { x: sum.x / ids.length, y: sum.y / ids.length }
}

function polar(point, centre) {
  return { r: Math.hypot(point.x - centre.x, point.y - centre.y), a: Math.atan2(point.y - centre.y, point.x - centre.x) }
}

const place = (centre, r, a) => ({ x: centre.x + r * Math.cos(a), y: centre.y + r * Math.sin(a) })
const each = (ids, make) => Object.fromEntries(ids.map((id) => [id, make(id)]))

/** How far each dancer shifts so that a ragged ring becomes an even one, keeping its order. */
export function evenly(state, ids, centre) {
  const sorted = ids.map((id) => ({ id, a: polar(state[id], centre).a })).sort((p, q) => p.a - q.a)
  const step = TURN / ids.length
  const shift = sorted.reduce((s, p, i) => s + p.a - i * step, 0) / ids.length
  return Object.fromEntries(sorted.map((p, i) => [p.id, i * step + shift - p.a]))
}

/**
 * Round a point: circles, stars, two-hand turns, swings, do-si-dos and promenades are all this move
 * with a different radius and a different idea of which way to look. `edge` is the share of the time
 * spent getting into the shape and `soft` how gently the turning starts, so that a star forms before
 * it goes round.
 */
export function around(ids, { centre, turns, r, even = false, shift, look = 'in', edge = 0.2, soft }) {
  return (state) => {
    const c = centre ?? middle(state, ids)
    const offsets = even ? evenly(state, ids, c) : (shift ?? {})
    const from = each(ids, (id) => polar(state[id], c))
    return (t) =>
      each(ids, (id) => {
        const w = bump(t, edge)
        const radius = typeof r === 'function' ? r(id) : (r ?? from[id].r)
        const a = from[id].a + turns * TURN * glide(t, soft) + (offsets[id] ?? 0) * w
        const f = { in: a + Math.PI, along: a + (Math.sign(turns) * Math.PI) / 2, still: state[id].f }[look]
        return { ...place(c, mix(from[id].r, radius, w), a), f }
      })
  }
}

/** The same move for several small groups at once, each round its own middle. */
export function together(groups, options) {
  return (state) => {
    const parts = groups.map((ids) => around(ids, options)(state))
    return (t) => Object.assign({}, ...parts.map((part) => part(t)))
  }
}

/** Forward and back, along the way each dancer faces. */
export function forwardAndBack(ids, distance, times = 1) {
  return (state) => (t) =>
    each(ids, (id) => {
      const { x, y, f } = state[id]
      const d = distance * Math.abs(Math.sin(Math.PI * t * times))
      return { x: x + d * Math.cos(f), y: y + d * Math.sin(f), f }
    })
}

/**
 * Along the big ring. `by` is the angle each dancer covers and `weave` how far they step to one side
 * on the way, so that people going opposite ways pass each other.
 */
export function alongRing(ids, { by, weave = () => 0, look = 'along' }) {
  return (state) => {
    const from = each(ids, (id) => polar(state[id], { x: 0, y: 0 }))
    return (t) =>
      each(ids, (id) => {
        const a = from[id].a + by(id) * glide(t)
        const r = from[id].r + weave(id, glide(t))
        const f = look === 'back' ? a - (Math.sign(by(id)) * Math.PI) / 2 : a + (Math.sign(by(id)) * Math.PI) / 2
        return { ...place({ x: 0, y: 0 }, r, a), f }
      })
  }
}

/** A couple spinning as it travels round the room. */
export function spinAlongRing(pairs, { by, spins, r }) {
  return (state) => {
    const from = pairs.map((pair) => {
      const c = middle(state, pair)
      return { pair, ring: polar(c, { x: 0, y: 0 }), own: each(pair, (id) => polar(state[id], c)) }
    })
    return (t) =>
      Object.assign(
        {},
        ...from.map(({ pair, ring, own }) => {
          const c = place({ x: 0, y: 0 }, ring.r, ring.a + by * glide(t))
          return each(pair, (id) => {
            // The couple as a whole turns with the ring, and on top of that it spins.
            const a = own[id].a + (by + spins * TURN) * glide(t)
            return { ...place(c, mix(own[id].r, r, bump(t)), a), f: a + Math.PI }
          })
        }),
      )
  }
}

/** A figure of eight for three in a line. Nobody meets in the middle, because each is a third of the way behind. */
export function reelOfThree([first, centre, last], width) {
  return (state) => {
    const c = state[centre]
    const axis = Math.atan2(state[first].y - c.y, state[first].x - c.x)
    const long = Math.hypot(state[first].x - c.x, state[first].y - c.y)
    const starts = { [first]: [0.25, 1 / 6], [centre]: [0.5, 0.5], [last]: [0.75, 5 / 6] }
    const at = (p) => {
      const along = long * Math.sin(p * TURN)
      const across = width * Math.sin(p * 2 * TURN)
      return {
        x: c.x + along * Math.cos(axis) - across * Math.sin(axis),
        y: c.y + along * Math.sin(axis) + across * Math.cos(axis),
      }
    }
    return (t) =>
      each([first, centre, last], (id) => {
        const p = mix(starts[id][0], starts[id][1], bump(t)) + glide(t)
        const here = at(p)
        const next = at(p + 0.01)
        return { ...here, f: Math.atan2(next.y - here.y, next.x - here.x) }
      })
  }
}

/** Rounds the corners of a route by cutting them, three times over. */
function rounded(points) {
  let path = points
  for (let pass = 0; pass < 3; pass++) {
    path = [
      path[0],
      ...path.slice(0, -1).flatMap((p, i) => {
        const q = path[i + 1]
        return [
          { x: mix(p.x, q.x, 0.25), y: mix(p.y, q.y, 0.25) },
          { x: mix(p.x, q.x, 0.75), y: mix(p.y, q.y, 0.75) },
        ]
      }),
      path.at(-1),
    ]
  }
  return path
}

/**
 * Everybody follows a route at the same walking speed, so a line keeps its spacing round a corner.
 * Whoever has the shortest way arrives first and waits.
 */
export function procession(routes, { look = 'travel', faceAtEnd } = {}) {
  return (state) => {
    const ids = Object.keys(routes)
    const paths = each(ids, (id) => {
      const points = rounded([state[id], ...routes[id]])
      const marks = [0]
      for (let i = 1; i < points.length; i++) {
        marks.push(marks[i - 1] + Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y))
      }
      return { points, marks, length: marks.at(-1) }
    })
    const longest = Math.max(...ids.map((id) => paths[id].length))
    return (t) =>
      each(ids, (id) => {
        const { points, marks, length } = paths[id]
        const walked = Math.min(length, longest * glide(t, 0.06))
        let i = 1
        while (i < marks.length - 1 && marks[i] < walked) i++
        const part = (walked - marks[i - 1]) / (marks[i] - marks[i - 1] || 1)
        const [p, q] = [points[i - 1], points[i]]
        const arrived = walked >= length
        const f = look === 'still' ? state[id].f : arrived && faceAtEnd ? faceAtEnd(id) : Math.atan2(q.y - p.y, q.x - p.x)
        return { x: mix(p.x, q.x, part), y: mix(p.y, q.y, part), f }
      })
  }
}
