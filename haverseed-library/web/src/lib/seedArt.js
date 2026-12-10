/**
 * Markings for the seed drawings. Every bean of a variety is marked a little differently, so the
 * markings are grown from the variety's name: the same name always gives the same seed.
 */
export function randomFrom(text) {
  let h = 2166136261
  for (const c of text) h = Math.imul(h ^ c.charCodeAt(0), 16777619)
  return () => {
    h = Math.imul(h ^ (h >>> 15), h | 1)
    h ^= h + Math.imul(h ^ (h >>> 7), h | 61)
    return ((h ^ (h >>> 14)) >>> 0) / 4294967296
  }
}

const round = (n) => Math.round(n * 10) / 10

/** A closed, wobbly outline around a point. */
export function blob(cx, cy, r, random, squash = 1, points = 7) {
  const at = Array.from({ length: points }, (_, i) => {
    const angle = (i / points) * Math.PI * 2
    const radius = r * (0.65 + random() * 0.7)
    return [cx + Math.cos(angle) * radius, cy + Math.sin(angle) * radius * squash]
  })
  const middle = (a, b) => [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
  const start = middle(at[points - 1], at[0])
  let d = `M${round(start[0])} ${round(start[1])}`
  at.forEach((p, i) => {
    const next = middle(p, at[(i + 1) % points])
    d += `Q${round(p[0])} ${round(p[1])} ${round(next[0])} ${round(next[1])}`
  })
  return `${d}Z`
}

export function mottle(name, count = 26) {
  const random = randomFrom(name)
  return Array.from({ length: count }, () =>
    blob(10 + random() * 80, 12 + random() * 72, 2 + random() * 6.5, random, 0.7),
  )
}

export function splashes(name) {
  const random = randomFrom(name)
  return Array.from({ length: 9 }, () => blob(14 + random() * 72, 16 + random() * 62, 4 + random() * 8, random, 0.5, 9))
}

/** Short hairs standing off an ellipse: tomato seed. */
export function fuzz(name, rx, ry) {
  const random = randomFrom(name)
  return Array.from({ length: 64 }, (_, i) => {
    const angle = (i / 64) * Math.PI * 2
    const out = 3 + random() * 4
    const [c, s] = [Math.cos(angle), Math.sin(angle)]
    return `M${round(50 + c * rx)} ${round(50 + s * ry)}l${round(c * out)} ${round(s * out)}`
  }).join('')
}
