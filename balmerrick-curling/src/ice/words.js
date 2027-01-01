import { hogToHog, inHouse, score, thrown } from './stones.js'
import { weightName } from './skip.js'

const metres = (n) => `${Math.abs(n).toFixed(2)} m`

export function broomWords(broom) {
  if (Math.abs(broom) < 0.005) return 'on the centre line'
  return `${metres(broom)} ${broom > 0 ? 'below' : 'above'} the centre line`
}

export function weightWords(speed) {
  const seconds = hogToHog(speed)
  return `${weightName(speed)}, ${seconds === null ? 'stops before the far hog line' : `${seconds.toFixed(1)} seconds`}`
}

export const pointsWords = ({ side, points }) => (side === null ? 'Nobody scores' : `${side === 'red' ? 'Red' : 'Yellow'} scores ${points}`)

/** What happened, in a sentence or two, for the result line and for screen readers. */
export function resultWords(world) {
  const own = thrown(world)
  const result = score(world.stones)
  const hit = world.hits.length > 0
  const removed = world.stones.filter((s) => s.out && s.id !== 'thrown').length
  const where = own.out
    ? hit ? 'Your stone rolled out of play.' : 'Your stone did not stay in play.'
    : inHouse(own) ? `Your stone stopped ${metres(Math.hypot(own.x, own.y))} from the middle.`
      : 'Your stone stopped short of the rings.'
  const cleared = removed ? ` ${removed === 1 ? 'One stone was' : `${removed} stones were`} knocked out.` : ''
  return `${where}${cleared} ${pointsWords(result)}.`
}

/** The position, for anybody who cannot see the drawing. */
export function positionWords(stones) {
  const live = stones.filter((s) => !s.out)
  if (live.length === 0) return 'The rings are empty.'
  return live.map((s) => {
    const along = s.x < -1.83 ? `${metres(s.x + 1.83)} in front of the rings` : `${metres(Math.hypot(s.x, s.y))} from the middle`
    return `${s.side === 'red' ? 'Red' : 'Yellow'} stone ${along}, ${broomWords(s.y)}`
  }).join('. ') + '.'
}
