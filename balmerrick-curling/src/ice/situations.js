const s = (id, side, x, y) => ({ id, side, x, y })

/** Six ends with one stone to come. Red throws last. `want` is the score that counts as making the shot. */
export const SITUATIONS = [
  {
    slug: 'last-rock', name: 'Draw for the win', want: 1,
    brief: 'All square, last end. Yellow has one stone, half on the rings. Get closer and you win.',
    stones: [s('y1', 'yellow', 1.1, 0.9), s('y2', 'yellow', -3.9, -1.3)],
  },
  {
    slug: 'hit-and-stay', name: 'Hit and stay', want: 2,
    brief: 'Your stone is already in the rings. Knock yellow out, keep your own shooter in, and take two.',
    stones: [s('y1', 'yellow', -0.2, 0.15), s('r1', 'red', 0.6, -1.15)],
  },
  {
    slug: 'round-the-guard', name: 'Round the corner', want: 1,
    brief: 'Yellow sits in the middle and has parked a guard right in front. There is no straight way in.',
    stones: [s('y1', 'yellow', 0.62, 0.1), s('y2', 'yellow', -3.1, 0)],
  },
  {
    slug: 'the-raise', name: 'Promote your own', want: 1,
    brief: 'Two guards block the draw, but one of them is yours. Hit it well and it becomes the winning stone.',
    stones: [s('r1', 'red', -2.5, 0.25), s('y1', 'yellow', 0.05, -0.75), s('y2', 'yellow', -4.3, -0.7), s('y3', 'yellow', 0.9, 0.9)],
  },
  {
    slug: 'the-double', name: 'Two for one', want: 2,
    brief: 'Two yellow stones, side by side and a little apart. One of yours waits at the back. Remove both.',
    stones: [s('y1', 'yellow', -0.35, -0.3), s('y2', 'yellow', 0.1, 0.2), s('r1', 'red', 1.35, -0.9)],
  },
  {
    slug: 'three-to-tie', name: 'Three to tie', want: 3,
    brief: 'Three behind with one stone left. Two of yours are in the rings. Yellow is nearest, and has a guard.',
    stones: [s('y1', 'yellow', 0.1, 0.35), s('r1', 'red', 0.55, -0.6), s('r2', 'red', -1.2, 1.0), s('y2', 'yellow', -3.6, 0.9)],
  },
]

export const situation = (slug) => SITUATIONS.find((x) => x.slug === slug) ?? SITUATIONS[0]
