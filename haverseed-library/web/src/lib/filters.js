/** The catalogue's filters live in the address, so a filtered list can be shared or bookmarked. */
import { canSow } from './months.js'

export function readFilters(search) {
  const params = new URLSearchParams(search)
  const month = Number(params.get('sow'))
  return {
    q: params.get('q') ?? '',
    crop: params.get('crop') ?? '',
    sow: Number.isInteger(month) && month >= 1 && month <= 12 ? month : 0,
    easy: params.get('easy') === '1',
    risk: params.get('risk') === '1',
  }
}

const TESTS = {
  q: (v, q) => `${v.name} ${v.crop} ${v.blurb}`.toLowerCase().includes(q.trim().toLowerCase()),
  crop: (v, crop) => v.crop === crop,
  sow: canSow,
  easy: (v) => v.level === 'easy',
  risk: (v) => v.at_risk,
}

export function applyFilters(varieties, filters, except) {
  const active = Object.entries(filters).filter(([name, value]) => value && name !== except)
  return varieties.filter((v) => active.every(([name, value]) => TESTS[name](v, value)))
}

/** How many each crop would show with the other filters as they are now. */
export function cropCounts(varieties, filters) {
  const counts = new Map(varieties.map((v) => [v.crop, 0]))
  for (const v of applyFilters(varieties, filters, 'crop')) counts.set(v.crop, counts.get(v.crop) + 1)
  return [...counts]
}
