/* A shot kept in the address, so that it can be sent to somebody. Anything odd in the address is ignored. */
export const LIMITS = { broom: [-2.2, 2.2], speed: [1.95, 3.4] }
export const SWEEPS = [[0, 'None'], [10, 'Last 10 m'], [28, 'All the way']]
export const FIRST_SHOT = { broom: 0, speed: 2.1, turn: 'in', sweep: 0 }

const within = (text, [low, high], fallback) => {
  const n = text === null || text.trim() === '' ? NaN : Number(text)
  return n >= low && n <= high ? n : fallback
}

export function readShot(params, fallback = FIRST_SHOT) {
  const sweep = Number(params.get('sweep'))
  return {
    broom: within(params.get('broom'), LIMITS.broom, fallback.broom),
    speed: within(params.get('speed'), LIMITS.speed, fallback.speed),
    turn: ['in', 'out'].includes(params.get('turn')) ? params.get('turn') : fallback.turn,
    sweep: params.has('sweep') && SWEEPS.some(([n]) => n === sweep) ? sweep : fallback.sweep,
  }
}

export function writeShot(shot, extra = {}) {
  const params = new URLSearchParams({ ...extra, broom: String(+shot.broom.toFixed(2)), speed: String(+shot.speed.toFixed(3)), turn: shot.turn, sweep: String(shot.sweep) })
  return `?${params}`
}
