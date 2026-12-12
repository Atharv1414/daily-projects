/**
 * The map of Kelderby and the courier routes. A port of api/src/cargo_bike_courier/network.py:
 * the street data is imported from contract/contract.json (only these two keys reach the
 * bundle), and tests/engine.test.js checks every route against the Python results.
 */
import { network, tariff } from '../../../contract/contract.json'

export { network, tariff }

export const PLACES = network.places
export const PLACE_BY_ID = Object.fromEntries(PLACES.map((p) => [p.id, p]))
export const STREETS = network.streets

function straightLength(a, b) {
  return Math.hypot(a.x - b.x, a.y - b.y) * network.metres_per_unit
}

// Python's round() rounds half to even; mirror it so lengths are identical.
function roundHalfEven(x) {
  const floor = Math.floor(x)
  if (Math.abs(x - floor - 0.5) < 1e-9) return floor % 2 === 0 ? floor : floor + 1
  return Math.round(x)
}

function makeLeg(street, start, end) {
  const a = PLACE_BY_ID[start]
  const b = PLACE_BY_ID[end]
  const length = roundHalfEven((straightLength(a, b) * street.bend) / 10) * 10
  const elevations =
    street.via_elevation_m == null
      ? [a.elevation_m, b.elevation_m]
      : [a.elevation_m, street.via_elevation_m, b.elevation_m]
  let climb = 0
  let descent = 0
  for (let i = 1; i < elevations.length; i += 1) {
    const d = elevations[i] - elevations[i - 1]
    if (d > 0) climb += d
    else descent -= d
  }
  const factor = street.surface === 'cobbles' ? network.cobble_factor : 1
  return {
    street: street.name,
    start,
    end,
    lengthM: length,
    climbM: climb,
    descentM: descent,
    surface: street.surface,
    elevations,
    effort: length * factor + network.climb_weight * climb,
  }
}

let graphCache = null
function graph() {
  if (graphCache) return graphCache
  graphCache = Object.fromEntries(PLACES.map((p) => [p.id, []]))
  for (const s of STREETS) {
    if (s.surface === 'steps') continue
    graphCache[s.a].push(makeLeg(s, s.a, s.b))
    graphCache[s.b].push(makeLeg(s, s.b, s.a))
  }
  return graphCache
}

const byCostThenName = (x, y) => x[0] - y[0] || (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0)

/** Dijkstra with the same tie-break as the Python heap: (cost, place id). */
function search(origin, destination, weight) {
  if (!PLACE_BY_ID[origin] || !PLACE_BY_ID[destination] || origin === destination) return null
  const g = graph()
  const best = { [origin]: 0 }
  const cameFrom = {}
  const heap = [[0, origin]]
  while (heap.length) {
    heap.sort(byCostThenName)
    const [cost, place] = heap.shift()
    if (place === destination) break
    if (cost > (best[place] ?? Infinity)) continue
    for (const leg of g[place]) {
      const candidate = cost + (weight === 'effort' ? leg.effort : leg.lengthM)
      if (candidate < (best[leg.end] ?? Infinity)) {
        best[leg.end] = candidate
        cameFrom[leg.end] = leg
        heap.push([candidate, leg.end])
      }
    }
  }
  if (!cameFrom[destination]) return null
  const legs = []
  for (let place = destination; place !== origin; place = cameFrom[place].start) legs.push(cameFrom[place])
  legs.reverse()
  return toRoute([origin, ...legs.map((l) => l.end)], legs)
}

function toRoute(places, legs) {
  const profile = [[0, PLACE_BY_ID[places[0]].elevation_m]]
  let travelled = 0
  for (const leg of legs) {
    if (leg.elevations.length === 3) profile.push([travelled + Math.floor(leg.lengthM / 2), leg.elevations[1]])
    travelled += leg.lengthM
    profile.push([travelled, leg.elevations[leg.elevations.length - 1]])
  }
  const sum = (key) => legs.reduce((t, l) => t + l[key], 0)
  return {
    places,
    streets: legs.map((l) => l.street),
    legs,
    distance_m: sum('lengthM'),
    climb_m: sum('climbM'),
    descent_m: sum('descentM'),
    effort: sum('effort'),
    profile,
  }
}

export const easiestRoute = (a, b) => search(a, b, 'effort')
export const shortestRoute = (a, b) => search(a, b, 'distance')

/** Streets the shortest route uses that the courier route avoids. */
export function avoidedStreets(easy, short) {
  if (!easy || !short) return []
  return short.streets.filter((s) => !easy.streets.includes(s))
}
