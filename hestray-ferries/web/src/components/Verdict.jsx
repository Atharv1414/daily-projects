import { metres, plural } from '../lib/format.js'
import { portName, useShip } from '../lib/ship.js'
import { FOOT } from '../lib/trip.js'

/** The answer in words. Everything the picture says is said here too. */
export function verdict(fit, trip, ship) {
  const free = Math.min(...fit.free_cm.slice(fit.board, fit.alight))
  if (fit.reason === 'passengers') return { yes: false, head: 'No seats left', detail: 'The deck may have room, but the ferry has all the people its certificate allows.' }
  if (trip.type === FOOT) return { yes: true, head: 'Come aboard', detail: 'Foot passengers walk on first. You don’t need a place on the deck.' }
  if (!fit.fits) {
    const needed = fit.needed_cm
    return {
      yes: false,
      head: 'It won’t fit',
      detail:
        free >= needed
          ? `There are ${metres(free)} free and you need ${metres(needed)}, but not in one piece. We tried moving the others around and nothing worked.`
          : `You need ${metres(needed)} of lane and the whole deck has ${metres(Math.max(0, free))} left.`,
    }
  }
  const moved = fit.others_moved
    ? ` To make room, ${plural(fit.others_moved, 'other vehicle')} will be put in a different lane.`
    : ''
  const through = fit.alight - fit.board === 2
  const order = through
    ? ' You are going all the way, so you drive on early and park deep.'
    : fit.alight === 1
      ? ` You park near the ramp, because ${portName(ship, fit.route[1])} is the first stop.`
      : ` You join at ${portName(ship, fit.route[1])}, in the space left by those who drove off.`
  return { yes: true, head: `It fits, in lane ${fit.lane}`, detail: `${order.trim()}${moved}` }
}

export function Verdict({ fit, trip, asking }) {
  const { data: ship } = useShip()
  if (!fit) return <div className="verdict verdict--wait" role="status"><p>Measuring the deck…</p></div>
  const { yes, head, detail } = verdict(fit, trip, ship)
  return (
    <div className={`verdict verdict--${yes ? 'yes' : 'no'}`} role="status" aria-busy={asking}>
      <p className="verdict__head">{head}</p>
      <p>{detail}</p>
    </div>
  )
}
