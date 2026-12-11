// How much paint a room needs, and the cheapest set of tins that holds it.

/** A standard UK internal door, 762 mm x 1981 mm. */
export const DOOR_AREA = 0.762 * 1.981

export const SURFACES = {
  repaint: { label: 'Repainting in a similar colour', coats: 2, mist: false },
  change: { label: 'A big change, dark to light or light to dark', coats: 3, mist: false },
  plaster: { label: 'New bare plaster (mist coat first)', coats: 2, mist: true },
}

/** A mist coat is thinned paint; bare plaster drinks it, so it uses about 20% more than a normal coat. */
export const MIST_FACTOR = 1.2
export const WASTAGE = 0.1

const LIMITS = { length: [0.5, 30], width: [0.5, 30], height: [1.8, 6], doors: [0, 10], windows: [0, 10], windowWidth: [0.3, 4], windowHeight: [0.3, 3] }

/** Reads raw form values; returns numbers plus a message for each field that is out of range. */
export function readRoom(raw) {
  const room = {}
  const errors = {}
  for (const [field, [min, max]] of Object.entries(LIMITS)) {
    const text = String(raw[field] ?? '').trim()
    const value = Number(text)
    if (text === '' || !Number.isFinite(value)) errors[field] = 'Enter a number'
    else if (value < min || value > max) errors[field] = `Enter a number from ${min} to ${max}`
    else if ((field === 'doors' || field === 'windows') && !Number.isInteger(value)) errors[field] = 'Enter a whole number'
    else room[field] = value
  }
  room.ceiling = raw.ceiling === true || raw.ceiling === 'yes'
  return { room, errors }
}

/** Wall and ceiling areas in square metres, with door and window openings taken off the walls. */
export function roomArea({ length, width, height, doors = 0, windows = 0, windowWidth = 0, windowHeight = 0, ceiling = false }) {
  const walls = 2 * (length + width) * height
  const openings = doors * DOOR_AREA + windows * windowWidth * windowHeight
  const net = Math.max(0, walls - openings)
  const ceilingArea = ceiling ? length * width : 0
  return { walls: round2(walls), openings: round2(openings), net: round2(net), ceiling: round2(ceilingArea), total: round2(net + ceilingArea) }
}

/** Litres for an area: coats x area / coverage, a heavier mist coat on new plaster, plus 10% for losses. */
export function litresNeeded({ area, coverage, coats, mist = false, wastage = WASTAGE }) {
  if (area <= 0) return 0
  const coatEquivalents = coats + (mist ? MIST_FACTOR : 0)
  return round2((area * coatEquivalents * (1 + wastage)) / coverage)
}

/**
 * The cheapest combination of pack sizes holding at least `litres`, by dynamic programming over
 * quarter-litre units (every pack size is a whole number of quarter litres). Ties go to the
 * combination with less paint left over, then to fewer tins.
 */
export function cheapestTins(sizes, litres) {
  if (!sizes.length) throw new Error('no pack sizes')
  if (litres <= 0) return { packs: [], cost: 0, litres: 0, spare: 0, tins: 0 }
  const unit = 0.25
  const units = sizes.map((s) => Math.round(s.litres / unit))
  if (units.some((u, i) => Math.abs(u * unit - sizes[i].litres) > 1e-9 || u <= 0)) throw new Error('pack sizes must be whole quarter litres')
  const need = Math.ceil(litres / unit - 1e-9)
  const top = need + Math.max(...units)
  const cost = new Array(top + 1).fill(Infinity)
  const tins = new Array(top + 1).fill(Infinity)
  const pick = new Array(top + 1).fill(-1)
  cost[0] = 0
  tins[0] = 0
  for (let u = 1; u <= top; u++) {
    sizes.forEach((size, i) => {
      const prev = u - units[i]
      if (prev < 0 || cost[prev] === Infinity) return
      const c = round2(cost[prev] + size.price)
      if (c < cost[u] || (c === cost[u] && tins[prev] + 1 < tins[u])) {
        cost[u] = c
        tins[u] = tins[prev] + 1
        pick[u] = i
      }
    })
  }
  let best = -1
  for (let u = need; u <= top; u++) {
    if (cost[u] === Infinity) continue
    if (best < 0 || cost[u] < cost[best] || (cost[u] === cost[best] && tins[u] < tins[best])) best = u
  }
  const counts = new Map()
  for (let u = best; u > 0; u -= units[pick[u]]) counts.set(pick[u], (counts.get(pick[u]) ?? 0) + 1)
  const packs = [...counts.entries()]
    .sort((a, b) => sizes[b[0]].litres - sizes[a[0]].litres)
    .map(([i, count]) => ({ ...sizes[i], count }))
  const total = round2(best * unit)
  return { packs, cost: cost[best], litres: total, spare: round2(total - litres), tins: tins[best] }
}

/** Buying only the biggest tins (what most people do) for comparison. */
export function biggestTinsOnly(sizes, litres) {
  const biggest = [...sizes].sort((a, b) => b.litres - a.litres)[0]
  const count = Math.max(1, Math.ceil(litres / biggest.litres - 1e-9))
  return { packs: [{ ...biggest, count }], cost: round2(count * biggest.price), litres: count * biggest.litres, spare: round2(count * biggest.litres - litres), tins: count }
}

const round2 = (v) => Math.round(v * 100) / 100
