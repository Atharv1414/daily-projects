/** Geometry for the top-down bowl drawing: one wedge per salad slot, plus speckles for texture. */

export const C = 100 // centre of a 200 x 200 drawing
export const INNER = 72

const point = (r, a) => [C + r * Math.cos(a), C + r * Math.sin(a)]
const f = (v) => Math.round(v * 10) / 10

/** SVG path for wedge i of n, starting at the top and going clockwise, with a small gap. */
export function wedge(i, n, r = INNER, gap = 0.035) {
  if (n === 1) return `M ${C - r} ${C} a ${r} ${r} 0 1 0 ${2 * r} 0 a ${r} ${r} 0 1 0 ${-2 * r} 0 Z`
  const a0 = -Math.PI / 2 + (i / n) * 2 * Math.PI + gap
  const a1 = -Math.PI / 2 + ((i + 1) / n) * 2 * Math.PI - gap
  const [x0, y0] = point(r, a0)
  const [x1, y1] = point(r, a1)
  const large = a1 - a0 > Math.PI ? 1 : 0
  const [cx0, cy0] = point(4, a0 + 0.3)
  return `M ${f(cx0)} ${f(cy0)} L ${f(x0)} ${f(y0)} A ${r} ${r} 0 ${large} 1 ${f(x1)} ${f(y1)} Z`
}

/** A small deterministic random generator, so a salad's speckles are the same every render. */
function rng(seed) {
  let h = 2166136261
  for (const ch of seed) h = Math.imul(h ^ ch.charCodeAt(0), 16777619)
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507)
    h = Math.imul(h ^ (h >>> 13), 3266489909)
    return ((h ^= h >>> 16) >>> 0) / 4294967296
  }
}

/** Speckles inside wedge i of n: [{ x, y, r, o }] with o an opacity. */
export function speckles(seed, i, n, count = 14) {
  const rand = rng(`${seed}:${i}:${n}`)
  const span = (2 * Math.PI) / n
  const out = []
  for (let k = 0; k < count; k += 1) {
    const a = -Math.PI / 2 + i * span + span * (0.15 + 0.7 * rand())
    const r = 14 + (INNER - 22) * Math.sqrt(rand())
    const [x, y] = point(r, a)
    out.push({ x: f(x), y: f(y), r: f(1.6 + rand() * 2.6), o: f(0.25 + rand() * 0.45) })
  }
  return out
}

/** Positions of the pieces of one topping (chunks of chicken, cubes of tofu) scattered in a ring. */
export function pieces(topping, index, count = 6) {
  const rand = rng(`${topping}:${index}`)
  return Array.from({ length: count }, (_, k) => {
    const a = (k / count) * 2 * Math.PI + index * 0.5 + rand() * 0.4
    const r = 16 + rand() * 30
    return { x: f(C + r * Math.cos(a)), y: f(C + r * Math.sin(a)), a: Math.round(rand() * 180) }
  })
}
