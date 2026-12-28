/**
 * The band's seven dances. Each is written the way a caller would teach it: who stands where, then
 * one figure after another. Where everybody ends up is worked out from that, never typed in.
 *
 * Larks stand on the left of a couple and robins on the right. Anybody can be either.
 */
import {
  TURN,
  alongRing,
  around,
  forwardAndBack,
  procession,
  reelOfThree,
  spinAlongRing,
  together,
} from './moves.js'

const range = (n) => Array.from({ length: n }, (_, i) => i)
const lark = (i) => `L${i}`
const robin = (i) => `R${i}`
const isLark = (id) => id[0] === 'L'
const number = (id) => Number(id.slice(1))
const UP = -Math.PI / 2

/** A dancer at some angle and distance from the middle of the room. */
const at = (a, r, f) => ({ x: r * Math.cos(a), y: r * Math.sin(a), f })

// ---- The Kettle's On: two lines, top couple to the bottom ----

function kettle() {
  const n = 4
  const y = (i) => (i - (n - 1) / 2) * 1.3
  const start = Object.fromEntries(
    range(n).flatMap((i) => [
      [lark(i), { x: -1, y: y(i), f: 0 }],
      [robin(i), { x: 1, y: y(i), f: Math.PI }],
    ]),
  )
  const everyone = Object.keys(start)
  const side = (id) => (isLark(id) ? -1 : 1)
  const gallop = (id) => {
    const x = side(id) * 0.38
    return [{ x, y: y(0) + 0.4 }, { x, y: y(3) + 0.3 }, { x, y: y(0) + 0.4 }, start[id]]
  }
  const peel = (id) => {
    const s = side(id)
    const out = [{ x: s, y: y(0) - 0.8 }, { x: s * 1.8, y: y(0) - 0.8 }]
    if (number(id) === 0) return [...out, { x: s * 1.8, y: y(3) }, { x: s, y: y(3) }]
    const home = y(number(id) - 1)
    return [...out, { x: s * 1.8, y: y(3) + 1.1 }, { x: s * 0.4, y: y(3) + 1.1 }, { x: s * 0.4, y: home }, { x: s, y: home }]
  }
  return {
    start,
    figures: [
      { bars: 4, name: 'Lines forward and back', say: 'Lines go forward, say hello, and back.', moves: [forwardAndBack(everyone, 0.65)] },
      {
        bars: 4,
        name: 'Two-hand turn',
        say: 'Take two hands with your partner, once round.',
        moves: [together(range(n).map((i) => [lark(i), robin(i)]), { turns: 1, r: 0.42 })],
      },
      {
        bars: 8,
        name: 'Gallop',
        say: 'Top couple, gallop down the middle. Everybody clap! And gallop home.',
        moves: [procession({ L0: gallop('L0'), R0: gallop('R0') }, { look: 'still' })],
      },
      {
        bars: 16,
        name: 'Peel off and arch',
        say: 'Peel away outside and follow your leader. Top couple make an arch at the bottom, the rest come through it and up.',
        moves: [
          procession(Object.fromEntries(everyone.map((id) => [id, peel(id)])), {
            faceAtEnd: (id) => (isLark(id) ? 0 : Math.PI),
          }),
        ],
      },
    ],
  }
}

// ---- Lantern Square: four couples round a square ----

function lantern() {
  const sides = range(4).map((k) => (k * TURN) / 4 + UP)
  const start = Object.fromEntries(
    sides.flatMap((a, k) => {
      const spread = Math.atan2(0.55, 1.5)
      const r = Math.hypot(0.55, 1.5)
      // Facing in from the top of the hall, your left hand points down the clock.
      return [
        [lark(k), at(a + spread, r, a + Math.PI)],
        [robin(k), at(a - spread, r, a + Math.PI)],
      ]
    }),
  )
  const everyone = Object.keys(start)
  const heads = ['L0', 'R0', 'L2', 'R2']
  const others = ['L1', 'R1', 'L3', 'R3']
  const couples = range(4).map((k) => [lark(k), robin(k)])
  const star = (ids, turns) => around(ids, { turns, r: 0.7, even: true, look: 'along', edge: 0.35, soft: 0.45 })
  return {
    start,
    figures: [
      { bars: 4, name: 'Circle left', say: 'All join hands and circle left.', moves: [around(everyone, { turns: 0.5, even: true })] },
      { bars: 4, name: 'Circle right', say: 'And back the way you came.', moves: [around(everyone, { turns: -0.5, even: true })] },
      { bars: 4, name: 'Heads forward and back', say: 'Top and bottom couples forward and back.', moves: [forwardAndBack(heads, 0.95)] },
      { bars: 4, name: 'Sides forward and back', say: 'Side couples, the same.', moves: [forwardAndBack(others, 0.95)] },
      { bars: 4, name: 'Heads right-hand star', say: 'Top and bottom, right hands in for a star.', moves: [star(heads, 1)] },
      { bars: 4, name: 'Heads left-hand star', say: 'Left hands back.', moves: [star(heads, -1)] },
      { bars: 4, name: 'Sides right-hand star', say: 'Sides, right hands in.', moves: [star(others, 1)] },
      { bars: 4, name: 'Sides left-hand star', say: 'Left hands back.', moves: [star(others, -1)] },
      { bars: 8, name: 'Swing', say: 'Everybody swing your partner!', moves: [together(couples, { turns: 3, r: 0.36 })] },
      {
        bars: 8,
        name: 'Promenade',
        say: 'Promenade the whole way home.',
        moves: [
          around(everyone, {
            centre: { x: 0, y: 0 },
            turns: -1,
            r: (id) => (isLark(id) ? 0.95 : 1.7),
            shift: Object.fromEntries(everyone.map((id) => [id, (isLark(id) ? -1 : 1) * Math.atan2(0.55, 1.5)])),
            look: 'along',
          }),
        ],
      },
    ],
  }
}

// ---- Two Rivers: couples facing couples, all the way round the room ----

function rivers() {
  const groups = 4
  const R = 3.6
  const ahead = 0.75 / R
  const start = {}
  const fours = range(groups).map((g) => {
    const a = (g * TURN) / groups + UP
    const [down, up] = [g * 2, g * 2 + 1]
    // Even couples travel clockwise, so their left hand is on the outside. Odd ones are the mirror.
    start[lark(down)] = at(a - ahead, R + 0.5, a - ahead + Math.PI / 2)
    start[robin(down)] = at(a - ahead, R - 0.5, a - ahead + Math.PI / 2)
    start[lark(up)] = at(a + ahead, R - 0.5, a + ahead - Math.PI / 2)
    start[robin(up)] = at(a + ahead, R + 0.5, a + ahead - Math.PI / 2)
    return [lark(down), robin(down), lark(up), robin(up)]
  })
  const everyone = Object.keys(start)
  const clockwise = (id) => (number(id) % 2 === 0 ? 1 : -1)
  const opposites = fours.flatMap(([a, b, c, d]) => [[a, d], [b, c]])
  const partners = fours.flatMap(([a, b, c, d]) => [[a, b], [c, d]])
  return {
    start,
    figures: [
      { bars: 4, name: 'Circle left', say: 'Four hands round to the left.', moves: [together(fours, { turns: 1, r: 0.85, even: true })] },
      { bars: 4, name: 'Circle right', say: 'And to the right.', moves: [together(fours, { turns: -1, r: 0.85, even: true })] },
      { bars: 4, name: 'Right-hand star', say: 'Right hands in, star.', moves: [together(fours, { turns: 1, r: 0.6, even: true, look: 'along' })] },
      { bars: 4, name: 'Left-hand star', say: 'Left hands back.', moves: [together(fours, { turns: -1, r: 0.6, even: true, look: 'along' })] },
      { bars: 4, name: 'Do-si-do opposite', say: 'Back to back with the one you are facing.', moves: [together(opposites, { turns: 1, r: 0.25, look: 'still' })] },
      { bars: 4, name: 'Do-si-do partner', say: 'Back to back with your partner.', moves: [together(partners, { turns: 1, r: 0.42, look: 'still' })] },
      { bars: 4, name: 'Forward and back', say: 'Take hands with your partner, forward and back.', moves: [forwardAndBack(everyone, 0.4)] },
      {
        bars: 4,
        name: 'Pass through',
        say: 'Pass right shoulders, and meet somebody new.',
        moves: [
          alongRing(everyone, {
            by: (id) => (clockwise(id) * TURN) / (groups * 2),
            weave: (id, t) => clockwise(id) * 0.26 * Math.min(1, Math.sin(Math.PI * t) * 1.6),
          }),
        ],
      },
    ],
  }
}

// ---- Rings of couples ----

/** Couples round one big ring, everybody facing in, robins on their lark's right. */
function ring(couples, R) {
  const step = TURN / (couples * 2)
  const start = {}
  range(couples).forEach((i) => {
    const a = i * 2 * step + UP
    start[lark(i)] = at(a + step / 2, R, a + step / 2 + Math.PI)
    start[robin(i)] = at(a - step / 2, R, a - step / 2 + Math.PI)
  })
  return start
}

function barley() {
  const n = 8
  const start = ring(n, 2.7)
  const everyone = Object.keys(start)
  const corners = range(n).map((i) => [lark(i), robin((i + 1) % n)])
  return {
    start,
    figures: [
      { bars: 8, name: 'Into the middle', say: 'Into the middle with a shout, and out. And again!', moves: [forwardAndBack(everyone, 1.1, 2)] },
      { bars: 4, name: 'Circle left', say: 'Circle left.', moves: [around(everyone, { turns: 0.25 })] },
      { bars: 4, name: 'Circle right', say: 'Circle right.', moves: [around(everyone, { turns: -0.25 })] },
      {
        bars: 8,
        name: 'Swing your corner',
        say: 'Let go of your partner. Turn to the person on your other side and swing.',
        moves: [together(corners, { turns: 2.5, r: 0.36 })],
      },
      {
        bars: 8,
        name: 'Promenade',
        say: 'This is your new partner. Promenade round the room.',
        moves: [
          around(everyone, {
            centre: { x: 0, y: 0 },
            turns: -0.5,
            r: (id) => (isLark(id) ? 2.3 : 3.1),
            // By now each robin is on the right of the lark they swung with.
            shift: Object.fromEntries(everyone.map((id) => [id, ((isLark(id) ? -1 : 1) * TURN) / (n * 4)])),
            look: 'along',
          }),
        ],
      },
    ],
  }
}

function plait() {
  const n = 8
  const step = TURN / (n * 2)
  const start = ring(n, 2.8)
  const everyone = Object.keys(start)
  return {
    start,
    figures: [
      { bars: 4, name: 'Circle left', say: 'One big ring, circle left.', moves: [around(everyone, { turns: 0.25 })] },
      { bars: 4, name: 'Circle right', say: 'And right.', moves: [around(everyone, { turns: -0.25 })] },
      {
        bars: 16,
        name: 'Grand chain',
        say: 'Face your partner. Right hand, pass by, left to the next, right to the next. Keep going until you meet your partner again!',
        moves: [
          alongRing(everyone, {
            by: (id) => (isLark(id) ? -0.5 : 0.5) * TURN,
            // In on one, out on the next. Two lines doing the opposite make a plait.
            weave: (id, t) => (isLark(id) ? -1 : 1) * 0.31 * Math.sin((Math.PI * t * 0.5 * TURN) / step),
          }),
        ],
      },
      {
        bars: 8,
        name: 'Swing',
        say: 'There they are. Swing!',
        moves: [together(range(n).map((i) => [lark(i), robin(i)]), { turns: 3, r: 0.36 })],
      },
    ],
  }
}

// ---- Magpie Threes: threes facing threes ----

function magpie() {
  const groups = 3
  const R = 3.7
  const ahead = 0.85 / R
  const start = {}
  const sixes = range(groups).map((g) => {
    const a = (g * TURN) / groups + UP
    const line = (first, sign) => {
      const ids = range(3).map((i) => (i === 1 ? lark(first) : robin(first + (i === 0 ? 0 : 1))))
      const angle = a - sign * ahead
      ids.forEach((id, i) => {
        // The first of the three stands on the left hand of the one in the middle.
        start[id] = at(angle, R + sign * (1 - i) * 0.95, angle + (sign * Math.PI) / 2)
      })
      return ids
    }
    return [line(g * 4, 1), line(g * 4 + 2, -1)]
  })
  const everyone = Object.keys(start)
  const threes = sixes.flat()
  const clockwise = (id) => (number(id) % 4 < 2 ? 1 : -1)
  return {
    start,
    figures: [
      { bars: 4, name: 'Circle left', say: 'Six hands round to the left.', moves: [together(sixes.map((s) => s.flat()), { turns: 0.6, r: 1.1, even: true })] },
      { bars: 4, name: 'Circle right', say: 'And back.', moves: [together(sixes.map((s) => s.flat()), { turns: -0.6, r: 1.1, even: true })] },
      { bars: 4, name: 'Turn the right', say: 'If you are in the middle, turn the one on your right.', moves: [together(threes.map(([, c, r]) => [c, r]), { turns: 1, r: 0.42 })] },
      { bars: 4, name: 'Turn the left', say: 'And the one on your left, by the left.', moves: [together(threes.map(([l, c]) => [l, c]), { turns: -1, r: 0.42 })] },
      { bars: 8, name: 'Reel of three', say: 'A figure of eight. If in doubt, keep moving.', moves: threes.map((ids) => reelOfThree(ids, 0.42)) },
      { bars: 4, name: 'Forward and back', say: 'Lines of three, forward and stamp, back and clap.', moves: [forwardAndBack(everyone, 0.45)] },
      {
        bars: 4,
        name: 'Pass through',
        say: 'Pass right shoulders to the next three.',
        moves: [
          alongRing(everyone, {
            by: (id) => (clockwise(id) * TURN) / (groups * 2),
            weave: (id, t) => clockwise(id) * 0.24 * Math.min(1, Math.sin(Math.PI * t) * 1.6),
          }),
        ],
      },
    ],
  }
}

// ---- Lamplighters: couples round the room, no set to remember ----

function lamplighters() {
  const n = 7
  const start = Object.fromEntries(
    range(n).flatMap((i) => {
      const a = (i * TURN) / n + UP
      return [
        [lark(i), at(a, 2.6, a - Math.PI / 2)],
        [robin(i), at(a, 3.4, a - Math.PI / 2)],
      ]
    }),
  )
  const everyone = Object.keys(start)
  const robins = everyone.filter((id) => !isLark(id))
  const walk = (turns, look) => alongRing(everyone, { by: () => turns * TURN, look })
  return {
    start,
    figures: [
      { bars: 2, name: 'Forward', say: 'Side by side, walk forward for four.', moves: [walk(-0.06)] },
      { bars: 2, name: 'Turn and back up', say: 'Turn round, keep going the same way, backwards.', moves: [walk(-0.06, 'back')] },
      { bars: 2, name: 'Forward again', say: 'Now forward, the way you came.', moves: [walk(0.06)] },
      { bars: 2, name: 'Turn and back up', say: 'Turn round, and back up.', moves: [walk(0.06, 'back')] },
      {
        bars: 4,
        name: 'Robins twirl',
        say: 'Robins, twirl under the arm.',
        moves: [
          (state) => {
            const twirls = robins.map((id) => {
              const { x, y, f } = state[id]
              const out = Math.atan2(y, x)
              return { id, x, y, f, out }
            })
            return (t) =>
              Object.fromEntries(
                twirls.map(({ id, x, y, f, out }) => {
                  const a = out + Math.PI + TURN * t
                  return [id, { x: x + 0.25 * (Math.cos(out) + Math.cos(a)), y: y + 0.25 * (Math.sin(out) + Math.sin(a)), f: f + 2 * TURN * t }]
                }),
              )
          },
        ],
      },
      {
        bars: 4,
        name: 'Polka',
        say: 'Take hold and polka!',
        moves: [spinAlongRing(range(n).map((i) => [lark(i), robin(i)]), { by: -0.12 * TURN, spins: 2, r: 0.34 })],
      },
    ],
  }
}

export const DANCES = [
  {
    id: 'lamplighters',
    name: 'Lamplighters',
    shape: 'Couples round the room',
    build: lamplighters,
    open: true,
    energy: 2,
    ease: 5,
    minutes: 9,
    blurb: 'No set to remember and nobody to let down. It fills the floor, so we nearly always start here.',
  },
  {
    id: 'kettle',
    name: 'The Kettle’s On',
    shape: 'Two long lines',
    build: kettle,
    energy: 3,
    ease: 4,
    minutes: 13,
    blurb: 'One couple gallops, everybody claps, and then the whole line peels away like a banana. Each couple gets a turn at the top.',
  },
  {
    id: 'lantern',
    name: 'Lantern Square',
    shape: 'Square of four couples',
    build: lantern,
    energy: 3,
    ease: 3,
    minutes: 14,
    blurb: 'Stars, circles and a promenade home. You keep your own partner and your own corner of the hall.',
  },
  {
    id: 'rivers',
    name: 'Two Rivers',
    shape: 'Couples facing couples',
    build: rivers,
    energy: 3,
    ease: 3,
    minutes: 12,
    blurb: 'Half the room flows one way and half the other. Every 32 bars you meet two new people, so by the end you have met everybody.',
  },
  {
    id: 'magpie',
    name: 'Magpie Threes',
    shape: 'Threes facing threes',
    build: magpie,
    energy: 4,
    ease: 2,
    minutes: 13,
    blurb: 'For a room with an odd number of anything. The figure of eight goes wrong the first time and right by the third.',
  },
  {
    id: 'barley',
    name: 'Barley Round',
    shape: 'One big ring',
    build: barley,
    energy: 4,
    ease: 4,
    minutes: 10,
    blurb: 'You swing with the person on your other side, and they become your partner. Good for a party where two families have just met.',
  },
  {
    id: 'plait',
    name: 'The Plaited Loaf',
    shape: 'One big ring',
    build: plait,
    energy: 5,
    ease: 2,
    minutes: 12,
    blurb: 'A grand chain half way round the room. From above it really does make a plait. Save it for the end, when people trust each other.',
  },
]

export const findDance = (id) => DANCES.find((dance) => dance.id === id)
