import { describe, expect, it } from 'vitest'
import contract from '../../contract/contract.json'
import { checkDigit, normaliseCode } from '../src/lib/codes.js'
import { km, localDate, pounds } from '../src/lib/format.js'
import { avoidedStreets, easiestRoute, PLACES, shortestRoute } from '../src/lib/kelderby.js'
import { parcelError, priceFor, quote, roundDiv } from '../src/lib/pricing.js'
import { readQuote, writeQuote } from '../src/lib/quoteUrl.js'
import { openDays } from '../src/pages/Send.jsx'

describe('pricing and routing agree with the Python API', () => {
  it.each(contract.price_cases.map((c) => [`${c.pickup}->${c.dropoff} ${c.size} ${c.speed}`, c]))('%s', (_name, c) => {
    const q = quote(c)
    expect(q.route.places).toEqual(c.expected.route.places)
    expect(q.route.streets).toEqual(c.expected.route.streets)
    expect(q.route.distance_m).toBe(c.expected.route.distance_m)
    expect(q.route.climb_m).toBe(c.expected.route.climb_m)
    expect(q.route.profile).toEqual(c.expected.route.profile)
    expect(q.shortest.distance_m).toBe(c.expected.shortest_distance_m)
    expect(q.price).toEqual(c.expected.price)
  })

  it('matches the recorded quote response, including the avoided street', () => {
    const r = contract.responses.quote
    const q = quote(r)
    expect(q.price).toEqual(r.price)
    expect(q.shortest.streets).toEqual(r.shortest.streets)
    expect(avoidedStreets(q.route, q.shortest).length).toBeGreaterThan(0)
  })

  it('finds a route between every pair of places and never beats the shortest on distance', () => {
    for (const a of PLACES) {
      for (const b of PLACES) {
        if (a.id === b.id) continue
        const easy = easiestRoute(a.id, b.id)
        const short = shortestRoute(a.id, b.id)
        expect(easy.places.at(-1)).toBe(b.id)
        expect(short.distance_m).toBeLessThanOrEqual(easy.distance_m)
        expect(easy.effort).toBeLessThanOrEqual(short.effort + 1e-9)
        expect(easy.streets).not.toContain('Castle Steps')
      }
    }
  })

  it('refuses impossible parcels with a useful message', () => {
    expect(parcelError('envelope', 3, 'scheduled')).toMatch(/at most 2 kg/)
    expect(parcelError('parcel', 0, 'scheduled')).toMatch(/at least 1/)
    expect(parcelError('parcel', 2.5, 'scheduled')).toMatch(/whole/)
    expect(priceFor(1000, 0, 'sofa', 1, 'scheduled')).toBeNull()
    expect(easiestRoute('market', 'market')).toBeNull()
  })

  it('rounds half up like the API', () => {
    expect(roundDiv(5, 10)).toBe(1)
    expect(roundDiv(4, 10)).toBe(0)
  })
})

describe('tracking codes', () => {
  it('accepts the sample codes in any case and with look-alike letters', () => {
    const code = contract.samples.on_its_way
    expect(normaliseCode(code)).toBe(code)
    expect(normaliseCode(code.toLowerCase().replace('-', ' '))).toBe(code)
    expect(normaliseCode(code.slice(3).replace(/0/g, 'O'))).toBe(code)
  })

  it('rejects typos through the check character', () => {
    const body = contract.samples.delivered.slice(3, 8)
    const wrong = body.slice(0, 4) + (body[4] === 'A' ? 'B' : 'A')
    expect(normaliseCode(`SS-${wrong}${checkDigit(body)}`)).toBeNull()
    expect(normaliseCode('SS-12')).toBeNull()
  })
})

describe('quote in the address', () => {
  it('round-trips and repairs bad values', () => {
    const q = { pickup: 'quay', dropoff: 'park', size: 'crate', kg: 42, speed: 'express' }
    expect(readQuote(writeQuote(q))).toEqual(q)
    expect(readQuote('?from=moon&to=moon&size=sofa&kg=999')).toEqual({
      pickup: 'station', dropoff: 'heights', size: 'parcel', kg: 4, speed: 'scheduled',
    })
    expect(readQuote('?from=heights&to=heights').dropoff).toBe('station')
    expect(readQuote('?size=envelope&kg=9').kg).toBe(2)
  })
})

describe('formatting and days', () => {
  it('formats money, distance and local times', () => {
    expect(pounds(1982)).toBe('£19.82')
    expect(km(2890)).toBe('2.89 km')
    expect(localDate('2026-12-14T08:00').getHours()).toBe(8)
  })

  it('skips Sundays when offering collection days', () => {
    const days = openDays(new Date(2026, 11, 12), 3) // Saturday
    expect(days).toEqual(['2026-12-12', '2026-12-14', '2026-12-15'])
  })
})
