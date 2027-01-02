/** A trip lives in the address, so it can be shared, bookmarked and survive a reload. */
import { parseMetres } from './format.js'

export const FOOT = 'foot'

export function readTrip(search, ship) {
  const query = new URLSearchParams(search)
  const ports = ship.ports.map((p) => p.code)
  const origin = ports.includes(query.get('from')) ? query.get('from') : ports[0]
  const wanted = query.get('to')
  const destination = ports.includes(wanted) && wanted !== origin ? wanted : ports.find((p) => p !== origin)
  const known = ship.vehicles.find((v) => v.code === query.get('vehicle'))
  const type = query.get('vehicle') === FOOT ? FOOT : (known?.code ?? 'car')
  const usual = ship.vehicles.find((v) => v.code === type)
  const people = Number(query.get('people'))
  return {
    origin,
    destination,
    type,
    length: type === FOOT ? '' : (query.get('length') ?? String(usual.length / 100)),
    height: type === FOOT ? '' : (query.get('height') ?? String(usual.height / 100)),
    people: Number.isInteger(people) && people >= 1 && people <= 9 ? people : 1,
  }
}

export function writeTrip(trip, extra = {}) {
  const query = new URLSearchParams({ ...extra, from: trip.origin, to: trip.destination, vehicle: trip.type })
  if (trip.type !== FOOT) {
    query.set('length', trip.length)
    query.set('height', trip.height)
  }
  query.set('people', String(trip.people))
  return query.toString()
}

/** What is wrong with the measurements, in words, or an empty object. */
export function tripErrors(trip, ship) {
  if (trip.type === FOOT) return {}
  const errors = {}
  const kind = ship.vehicles.find((v) => v.code === trip.type)
  const length = parseMetres(trip.length)
  const height = parseMetres(trip.height)
  if (length === null) errors.length = 'Give the length in metres, like 4.5'
  else if (length < kind.shortest || length > kind.longest) {
    errors.length = `Between ${kind.shortest / 100} and ${kind.longest / 100} metres for this kind of vehicle`
  }
  const highest = Math.max(...ship.lanes.map((l) => l.height)) - 10
  if (height === null) errors.height = 'Give the height in metres, like 1.65'
  else if (height < 80 || height > highest) errors.height = `Between 0.8 and ${highest / 100} metres, roof load included`
  return errors
}

/** The body the API expects. */
export function tripBody(trip) {
  return {
    origin: trip.origin,
    destination: trip.destination,
    passengers: trip.people,
    vehicle:
      trip.type === FOOT
        ? null
        : { type: trip.type, length_cm: parseMetres(trip.length), height_cm: parseMetres(trip.height) },
  }
}
