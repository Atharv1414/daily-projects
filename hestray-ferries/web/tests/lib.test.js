import { describe, expect, it } from 'vitest'
import contract from '../../contract/contract.json'
import { describeLane } from '../src/components/DeckPlan.jsx'
import { verdict } from '../src/components/Verdict.jsx'
import { addDays, clock, day, metres, parseMetres, plural, pounds } from '../src/lib/format.js'
import { readTrip, tripBody, tripErrors, writeTrip } from '../src/lib/trip.js'

const ship = contract.ship.response

describe('formats', () => {
  it.each([['4.5', 450], ['4,85', 485], [' 11 m ', 1100], ['4.05', 405], ['', null], ['long', null], ['4.555', null], ['-3', null], ['450', null]])('reads %j as %j cm', (text, cm) => {
    expect(parseMetres(text)).toBe(cm)
  })
  it('never shifts a pier time into another zone', () => {
    expect(day('2027-05-14T00:10')).toBe('Friday 14 May')
    expect(clock('2027-05-14T00:10')).toBe('00:10')
    expect(addDays('2027-03-27', 2)).toBe('2027-03-29')
  })
  it('writes money, lengths and counts', () => {
    expect(pounds(2320)).toBe('£23.20')
    expect(metres(1090)).toBe('10.9 m')
    expect(plural(1, 'seat')).toBe('1 seat')
    expect(plural(2, 'person', 'people')).toBe('2 people')
  })
})

describe('a trip in the address', () => {
  it('survives a round trip', () => {
    const trip = { origin: 'HES', destination: 'HSK', type: 'van', length: '5.9', height: '2.4', people: 3 }
    expect(readTrip(`?${writeTrip(trip)}`, ship)).toEqual(trip)
  })
  it('falls back to something sensible when the address is nonsense', () => {
    expect(readTrip('?from=XXX&to=KIL&vehicle=tank&people=99', ship)).toEqual({ origin: 'KIL', destination: 'HES', type: 'car', length: '4.5', height: '1.65', people: 1 })
  })
  it('sends no vehicle for foot passengers', () => {
    const trip = readTrip('?vehicle=foot', ship)
    expect(tripErrors(trip, ship)).toEqual({})
    expect(tripBody(trip).vehicle).toBeNull()
  })
  it('has the same size limits as the API', () => {
    const car = readTrip('?vehicle=car&length=9', ship)
    expect(tripErrors(car, ship).length).toMatch('Between 2.5 and 5.6')
    expect(contract.fit_bad_length.response.message).toMatch('between 2.5 and 5.6')
    expect(tripErrors({ ...car, length: '4.5', height: '4.31' }, ship).height).toMatch('4.3')
    expect(tripErrors({ ...car, length: 'x', height: '' }, ship)).toEqual({ length: 'Give the length in metres, like 4.5', height: 'Give the height in metres, like 1.65' })
  })
  it('builds the body that the contract recorded', () => {
    expect(tripBody({ ...readTrip('', ship), people: 2 })).toEqual(contract.fit_car.request)
  })
})

describe('the answer in words', () => {
  const say = (name, type = 'car') => verdict(contract[name].response, { type }, ship)
  it('says which lane, and why there', () => {
    expect(say('fit_car').head).toMatch(/^It fits, in lane \d$/)
    expect(say('fit_car').detail).toMatch('near the ramp, because Hestray is the first stop')
    expect(say('fit_through').detail).toMatch('park deep')
  })
  it('admits when others are moved', () => {
    expect(say('fit_moves').detail).toMatch('16 other vehicles will be put in a different lane')
  })
  it('explains a deck with enough metres and no place', () => {
    expect(say('fit_full', 'lorry').detail).toMatch('There are 13.1 m free and you need 10.9 m, but not in one piece')
  })
  it('is plain when there are not enough metres at all', () => {
    const fit = { ...contract.fit_full.response, free_cm: [500, 4000] }
    expect(verdict(fit, { type: 'lorry' }, ship).detail).toMatch('the whole deck has 5 m left')
  })
  it('separates seats from deck', () => {
    expect(verdict({ ...contract.fit_foot.response, fits: false, reason: 'passengers' }, { type: 'foot' }, ship).head).toBe('No seats left')
    expect(say('fit_foot', 'foot').head).toBe('Come aboard')
  })
})

describe('the picture in words', () => {
  const route = ['KIL', 'HES', 'HSK']
  it('reads a lane from the closed end to the ramp', () => {
    const spots = [
      { lane: 2, start_cm: 900, alight: 1, yours: true },
      { lane: 2, start_cm: 0, alight: 2 },
      { lane: 2, start_cm: 400, alight: 2 },
      { lane: 2, start_cm: 1400, alight: 1 },
    ]
    expect(describeLane(ship, route, spots, 2)).toBe('Lane 2: 2 vehicles for Outer Hesk, then yours, then 1 vehicle for Hestray.')
    expect(describeLane(ship, route, spots, 1)).toBe('Lane 1: empty.')
  })
  it('never draws a recorded vehicle past the end of its lane or on top of another', () => {
    for (const name of ['fit_car', 'fit_lorry', 'fit_through', 'fit_moves', 'fit_full']) {
      for (const leg of contract[name].response.deck) {
        for (const lane of ship.lanes) {
          let end = 0
          for (const s of leg.filter((v) => v.lane === lane.number)) {
            expect(s.start_cm).toBeGreaterThanOrEqual(end)
            end = s.start_cm + s.length_cm
          }
          expect(end).toBeLessThanOrEqual(lane.length)
        }
      }
    }
  })
})
