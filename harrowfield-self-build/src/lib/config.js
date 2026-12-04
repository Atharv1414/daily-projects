import { DESIGNS, SPECS, designById } from '../data/designs.js'
import { dayOfYear } from './sun.js'

export const DEFAULT_CONFIG = { d: 'longhouse', b: 3, s: 'enhanced', turned: false, pv: 4, day: dayOfYear(3, 21), t: 13 * 60 }

const clampInt = (value, min, max, fallback) => {
  const n = Number.parseInt(value, 10)
  return Number.isFinite(n) && n >= min && n <= max ? n : fallback
}

/** Reads a configuration from the address bar, repairing anything missing or out of range. */
export function configFromQuery(query) {
  const design = designById(query.d) ?? designById(DEFAULT_CONFIG.d)
  const beds = Object.keys(design.variants).map(Number)
  const b = clampInt(query.b, 1, 6, DEFAULT_CONFIG.b)
  return {
    d: design.id,
    b: beds.includes(b) ? b : beds.includes(DEFAULT_CONFIG.b) ? DEFAULT_CONFIG.b : beds[0],
    s: SPECS.some((s) => s.id === query.s) ? query.s : DEFAULT_CONFIG.s,
    turned: query.turned === '1',
    pv: Math.min(clampInt(query.pv, 0, 8, DEFAULT_CONFIG.pv), Math.floor(design.variants[beds.includes(b) ? b : beds[0]].maxKwp)),
    day: clampInt(query.day, 1, 365, DEFAULT_CONFIG.day),
    t: clampInt(query.t, 0, 1439, DEFAULT_CONFIG.t),
  }
}

export function configToQuery(c) {
  return { d: c.d, b: c.b, s: c.s, turned: c.turned ? '1' : undefined, pv: c.pv, day: c.day, t: c.t }
}

export const DESIGN_IDS = DESIGNS.map((d) => d.id)
