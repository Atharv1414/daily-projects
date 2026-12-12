/** The quote lives in the address so it can be shared: /send?from=station&to=heights&size=parcel&kg=4 */
import { PLACE_BY_ID } from './kelderby.js'
import { SIZES, SPEEDS } from './pricing.js'

export const DEFAULT_QUOTE = { pickup: 'station', dropoff: 'heights', size: 'parcel', kg: 4, speed: 'scheduled' }

export function readQuote(search) {
  const params = new URLSearchParams(search)
  const pick = (key, valid, fallback) => {
    const value = params.get(key)
    return value && valid(value) ? value : fallback
  }
  const q = {
    pickup: pick('from', (v) => v in PLACE_BY_ID, DEFAULT_QUOTE.pickup),
    dropoff: pick('to', (v) => v in PLACE_BY_ID, DEFAULT_QUOTE.dropoff),
    size: pick('size', (v) => v in SIZES, DEFAULT_QUOTE.size),
    speed: pick('speed', (v) => v in SPEEDS, DEFAULT_QUOTE.speed),
    kg: DEFAULT_QUOTE.kg,
  }
  const kg = Number(params.get('kg'))
  if (Number.isInteger(kg) && kg >= 1 && kg <= SIZES[q.size].max_kg) q.kg = kg
  else q.kg = Math.min(DEFAULT_QUOTE.kg, SIZES[q.size].max_kg)
  if (q.pickup === q.dropoff) q.dropoff = q.pickup === 'heights' ? 'station' : 'heights'
  return q
}

export function writeQuote(q) {
  const params = new URLSearchParams({ from: q.pickup, to: q.dropoff, size: q.size, kg: String(q.kg), speed: q.speed })
  return `?${params}`
}
