import { recipeFor } from './recipes.js'

/** A small seeded random generator, so a dish is drawn the same on the server, in the browser and every day. */
function random(seed) {
  let h = 2166136261
  for (const ch of seed) h = Math.imul(h ^ ch.charCodeAt(0), 16777619)
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507) + 0x6d2b79f5
    const t = Math.imul(h ^ (h >>> 13), 3266489909)
    return ((t ^ (t >>> 16)) >>> 0) / 4294967296
  }
}

const round = (n) => Math.round(n * 10) / 10

/** Finds a spot inside the shape that is far from the pieces already there: the best of a few tries. */
function spot(next, inside, taken) {
  let best = null
  for (let tries = 0; tries < 14; tries += 1) {
    const p = inside(next)
    const gap = taken.length ? Math.min(...taken.map((t) => (t.x - p.x) ** 2 + (t.y - p.y) ** 2)) : Infinity
    if (!best || gap > best.gap) best = { ...p, gap }
  }
  return best
}

function scatter(seed, pieces, inside, amount = 1) {
  const next = random(seed)
  const out = []
  for (const [name, count, scale] of pieces) {
    const same = []
    for (let i = 0; i < Math.max(1, Math.round(count * amount)); i += 1) {
      const p = spot(next, inside, same)
      same.push(p)
      out.push({ name, x: round(p.x), y: round(p.y), turn: Math.round(next() * 360), scale: round(scale * (0.88 + next() * 0.24) * 100) / 100 })
    }
  }
  return out
}

/** A heap on an oval platter centred on 0,0. */
export function platter(id, rx, ry, amount = 1) {
  const recipe = recipeFor(id)
  const inside = (next) => {
    const a = next() * Math.PI * 2
    const r = Math.sqrt(next())
    return { x: Math.cos(a) * r * rx, y: Math.sin(a) * r * ry }
  }
  return { bed: recipe.bed, pieces: scatter(id, recipe.pieces, inside, amount) }
}

/** Shares of a bowl meet along a gentle curve, like spooned food, so angles bend with distance from the centre. */
const bend = (d, r) => 0.42 * Math.sin((Math.PI * d) / r / 1.15)
const edge = (i, n) => (i / n) * Math.PI * 2 - Math.PI / 2

/** One salad's share of a round bowl: slot `i` of `n`, inside radius r. Pieces stray over the edges, so neighbours mingle. */
export function share(id, i, n, r) {
  const recipe = recipeFor(id)
  const inside = (next) => {
    const d = (0.16 + 0.84 * Math.sqrt(next())) * r
    const a = edge(i, n) + ((0.02 + next() * 0.96) * Math.PI * 2) / n + bend(d, r)
    return { x: Math.cos(a) * d, y: Math.sin(a) * d }
  }
  return { bed: recipe.bed, pieces: scatter(`${id}${i}/${n}`, recipe.pieces, inside, Math.min(1, 1.5 / n)) }
}

/** The outline of a share. */
export function wedge(i, n, r) {
  const steps = [0.2, 0.4, 0.6, 0.8, 1].map((k) => k * r)
  const at = (k, d) => `${round(Math.cos(edge(k, n) + bend(d, r)) * d)} ${round(Math.sin(edge(k, n) + bend(d, r)) * d)}`
  const out = steps.map((d) => `L${at(i, d)}`).join('')
  const back = [...steps].reverse().map((d) => `L${at(i + 1, d)}`).join('')
  return `M0 0${out}A${r} ${r} 0 0 1 ${back.slice(1)}z`
}
