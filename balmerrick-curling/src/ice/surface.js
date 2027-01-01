import { CURL, FRICTION } from './stones.js'

/**
 * How the ice changes after it has been pebbled. Fresh droplets are tall and a little slow. Play polishes them and the
 * ice gets quicker for a few hours. Then they wear flat and frost over, and it slows again and stops bending.
 * The shape is the one ice makers describe; the exact numbers are ours.
 */
export function iceAfter(hours) {
  const h = Math.min(8, Math.max(0, hours))
  const polish = Math.exp(-((h - 3) ** 2) / 4.5)
  const wear = Math.max(0, h - 4.5) / 3.5
  return {
    friction: FRICTION * (1.06 - 0.1 * polish + 0.16 * wear),
    curl: CURL * (0.9 + 0.2 * polish - 0.45 * wear),
  }
}
