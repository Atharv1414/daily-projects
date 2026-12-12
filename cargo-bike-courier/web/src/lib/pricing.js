/**
 * The price, in integer pence. A line-for-line port of api/src/cargo_bike_courier/pricing.py;
 * tests/engine.test.js replays every price case in contract/contract.json against it.
 */
import { easiestRoute, shortestRoute, tariff } from './kelderby.js'

// contract.json sorts its keys, so the display order is set here: smallest load first.
const ordered = (obj, keys) => Object.fromEntries(keys.map((k) => [k, obj[k]]))
export const SIZES = ordered(tariff.sizes, ['envelope', 'parcel', 'crate', 'bulky'])
export const SPEEDS = ordered(tariff.speeds, ['scheduled', 'same_day', 'express'])

export function roundDiv(numerator, denominator) {
  return Math.floor((2 * numerator + denominator) / (2 * denominator))
}

export function ceilDiv(numerator, denominator) {
  return Math.ceil(numerator / denominator)
}

/** Returns an error message, or null when the parcel is acceptable. */
export function parcelError(size, kg, speed) {
  const spec = SIZES[size]
  if (!spec) return 'Choose what you are sending.'
  if (!SPEEDS[speed]) return 'Choose how quickly it needs to arrive.'
  if (!Number.isInteger(kg) || kg < 1) return 'Enter the weight in whole kilograms, at least 1.'
  if (kg > spec.max_kg) return `${spec.label} can weigh at most ${spec.max_kg} kg.`
  return null
}

export function priceFor(distanceM, climbM, size, kg, speed) {
  if (parcelError(size, kg, speed)) return null
  const t = tariff
  const spec = SIZES[size]
  const distance = ceilDiv(distanceM, 100) * t.per_100m_pence
  const climb = climbM * t.per_climb_m_pence
  const weight = Math.max(0, kg - spec.included_kg) * t.per_extra_kg_pence
  const beforeSpeed = t.base_pence + distance + climb + spec.surcharge_pence + weight
  const rule = SPEEDS[speed]
  const speedPence = roundDiv(beforeSpeed * (rule.percent - 100), 100) + rule.flat_pence
  const subtotal = beforeSpeed + speedPence
  const vat = roundDiv(subtotal * t.vat_percent, 100)
  return {
    base_pence: t.base_pence,
    distance_pence: distance,
    climb_pence: climb,
    size_pence: spec.surcharge_pence,
    weight_pence: weight,
    speed_pence: speedPence,
    subtotal_pence: subtotal,
    vat_pence: vat,
    total_pence: subtotal + vat,
    rider_pay_pence: roundDiv(subtotal * t.rider_share_percent, 100),
    co2e_saved_g: roundDiv(distanceM * t.van_g_co2e_per_km, 1000),
  }
}

export function quote({ pickup, dropoff, size, kg, speed }) {
  const route = easiestRoute(pickup, dropoff)
  if (!route) return null
  const price = priceFor(route.distance_m, route.climb_m, size, kg, speed)
  if (!price) return null
  return { route, shortest: shortestRoute(pickup, dropoff), price, bike: SIZES[size].bike }
}
