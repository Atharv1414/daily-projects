import { describe, expect, it } from 'vitest'
import { gmst, moonPhase, night, planet, separation, sun, toHorizontal } from '../src/lib/astro.js'
import { bookedFor, cancelBooking, loadBookings, saveBooking } from '../src/lib/bookings.js'
import { isPublicEvening, publicSessions, sessionOn, spacesLeft } from '../src/lib/sessions.js'
import { describeIsFine, limitingMagnitude, skyAt } from './helpers.js'
import { bestPrice, bookingRef, checkDetails, checkParty } from '../src/lib/tickets.js'
import { addDays, eveningInstant, formatTime, fromUk, isoDate, parseIsoDate, ukOffsetMinutes } from '../src/lib/time.js'
import { phaseForDay, starsVisible } from '../src/pages/Learn.jsx'
import { checkEnquiry, quote } from '../src/pages/Schools.jsx'

const memory = () => {
  const data = new Map()
  return { getItem: (k) => data.get(k) ?? null, setItem: (k, v) => data.set(k, String(v)) }
}

describe('astronomy', () => {
  it('puts the June solstice Sun at +23.4° declination', () => {
    expect(sun(new Date('2026-06-21T12:00:00Z')).dec).toBeCloseTo(23.44, 1)
  })

  it('matches the USNO sidereal time at J2000 noon', () => {
    expect(gmst(new Date('2000-01-01T12:00:00Z'))).toBeCloseTo(280.46, 2)
  })

  it.each([
    ['2026-12-09T00:00:00Z', 0, 0.01],
    ['2026-12-24T01:30:00Z', 0.99, 1],
  ])('knows the phase on %s', (when, lo, hi) => {
    const { illumination } = moonPhase(new Date(when))
    expect(illumination).toBeGreaterThanOrEqual(lo)
    expect(illumination).toBeLessThanOrEqual(hi)
  })

  it('keeps Polaris within a degree of our latitude all night', () => {
    for (const h of [18, 21, 0, 3]) {
      const alt = toHorizontal(37.95, 89.26, new Date(Date.UTC(2026, 11, h < 12 ? 15 : 14, h)), { lat: 53.79, lon: -2.04 }).alt
      expect(Math.abs(alt - 53.79)).toBeLessThan(1)
    }
  })

  it('never lets Venus stray more than 47° from the Sun', () => {
    for (let d = 0; d < 600; d += 15) {
      const date = new Date(Date.UTC(2026, 0, 1 + d))
      expect(separation(planet('Venus', date), sun(date))).toBeLessThan(47.5)
    }
  })

  it('gives a December night about 12 hours of darkness and a midsummer night none', () => {
    const dec = night(fromUk(2026, 12, 14, 12))
    expect(dec.darkHours).toBeGreaterThan(11.5)
    expect(formatTime(dec.evening.sunset)).toMatch(/^15:4\d$/)
    const june = night(fromUk(2026, 6, 21, 12))
    expect(june.evening.astronomical).toBeNull()
    expect(june.darkHours).toBe(0)
  })
})

describe('UK time', () => {
  it('handles BST and GMT', () => {
    expect(ukOffsetMinutes(new Date('2026-07-01T12:00:00Z'))).toBe(60)
    expect(ukOffsetMinutes(new Date('2026-12-01T12:00:00Z'))).toBe(0)
    expect(fromUk(2026, 7, 1, 21, 0).toISOString()).toBe('2026-07-01T20:00:00.000Z')
  })

  it('counts evening minutes past midnight into the next day', () => {
    expect(eveningInstant('2026-12-31', 13 * 60).toISOString()).toBe('2027-01-01T01:00:00.000Z')
    expect(isoDate(eveningInstant('2026-12-31', 13 * 60))).toBe('2027-01-01')
  })

  it('rejects impossible dates', () => {
    expect(parseIsoDate('2026-02-30')).toBeNull()
    expect(parseIsoDate('nonsense')).toBeNull()
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
  })
})

describe('sessions', () => {
  it('runs on Fridays and Saturdays only, closed at Christmas', () => {
    const list = publicSessions('2026-12-14', 3)
    expect(list.map((s) => s.date)).toEqual(['2026-12-18', '2026-12-19', '2027-01-02'])
    expect(isPublicEvening('2026-12-25')).toBe(false)
    expect(isPublicEvening('2026-12-15')).toBe(false)
  })

  it('picks the theme from the Moon', () => {
    expect(sessionOn('2027-01-08').theme).toBe('deep')
    expect(sessionOn('2027-01-22').theme).toBe('moon')
    expect(sessionOn('2027-06-18').theme).toBe('light')
  })

  it('opens no earlier than 18:30 and no later than 22:00', () => {
    expect(formatTime(sessionOn('2026-12-18').start)).toBe('18:30')
    expect(formatTime(sessionOn('2027-06-18').start)).toBe('22:00')
  })

  it('subtracts bookings made in this browser from the places left', () => {
    const s = sessionOn('2026-12-18')
    expect(spacesLeft(s, 3)).toBe(s.capacity - s.booked - 3)
    expect(spacesLeft(s, 99)).toBe(0)
  })
})

describe('tickets', () => {
  it('uses a family ticket only when it is cheaper', () => {
    expect(bestPrice({ adult: 2, child: 2 })).toMatchObject({ total: 24, families: 1, saving: 4 })
    expect(bestPrice({ adult: 2, child: 1 })).toMatchObject({ total: 23, families: 0, saving: 0 })
    expect(bestPrice({ adult: 3, child: 4, concession: 1 })).toMatchObject({ total: 24 + 9 + 10 + 7, families: 1 })
  })

  it.each([
    [{ adult: 0, child: 0 }, 24, 'Choose at least one ticket'],
    [{ adult: 0, child: 2 }, 24, 'Children must come with an adult'],
    [{ adult: 1, child: 5 }, 24, 'One adult can bring up to four children'],
    [{ adult: 9 }, 24, 'Groups of more than 8'],
    [{ adult: 3 }, 2, 'Only 2 spaces are left'],
    [{ adult: 1 }, 0, 'This evening is full'],
  ])('refuses %o with %i places', (party, spaces, message) => {
    expect(checkParty(party, spaces).map((e) => e.message).join(' | ')).toContain(message)
  })

  it('checks details with helpful messages', () => {
    const errors = checkDetails({ name: '', email: 'not-an-email', phone: '123', agree: false }).map((e) => e.field)
    expect(errors).toEqual(['name', 'email', 'phone', 'agree'])
    expect(checkDetails({ name: 'Ada', email: 'ada@example.com', phone: '07700 900123', agree: true })).toEqual([])
  })

  it('makes references without look-alike characters', () => {
    const ref = bookingRef('2026-12-18|ada@example.com|2|1')
    expect(ref).toMatch(/^FMO-[A-HJ-NP-Z2-9]{6}$/)
    expect(bookingRef('same')).toBe(bookingRef('same'))
  })
})

describe('bookings in this browser', () => {
  it('saves, counts and cancels', () => {
    const storage = memory()
    saveBooking({ ref: 'FMO-AAAAAA', session: '2026-12-18', people: 3, total: 27 }, storage)
    saveBooking({ ref: 'FMO-BBBBBB', session: '2026-12-18', people: 2, total: 18 }, storage)
    expect(bookedFor('2026-12-18', loadBookings(storage))).toBe(5)
    cancelBooking('FMO-AAAAAA', storage)
    expect(loadBookings(storage).map((b) => b.ref)).toEqual(['FMO-BBBBBB'])
  })

  it('survives corrupted storage', () => {
    const storage = memory()
    storage.setItem('ferncliffe.bookings.v1', '{nope')
    expect(loadBookings(storage)).toEqual([])
  })
})

describe('sky and guides', () => {
  it('lists Saturn and hides daytime stars', () => {
    const night9 = skyAt(eveningInstant('2026-12-14', 9 * 60))
    expect(night9.planets.find((p) => p.name === 'Saturn').alt).toBeGreaterThan(20)
    expect(night9.darkness).toBe('dark')
    const noon = skyAt(eveningInstant('2026-12-14', 0))
    expect(noon.darkness).toBe('day')
    expect(limitingMagnitude(noon)).toBeLessThan(0)
    expect(describeIsFine(night9)).toBe(true)
  })

  it('draws the phase demo from the day of the month', () => {
    expect(phaseForDay(0).illumination).toBeCloseTo(0)
    expect(phaseForDay(14.765).illumination).toBeCloseTo(1)
    expect(phaseForDay(7).waxing).toBe(true)
  })

  it('estimates stars visible for a Bortle class', () => {
    expect(starsVisible(6.1)).toBeGreaterThan(2000)
    expect(starsVisible(3.1)).toBeLessThan(120)
  })

  it('prices school visits with a minimum and free adults', () => {
    expect(quote(12)).toEqual({ pupils: 12, total: 120, adultsFree: 2 })
    expect(quote(30)).toEqual({ pupils: 30, total: 180, adultsFree: 5 })
    expect(checkEnquiry({ school: '', email: 'x', workshop: '', pupils: '70' }).length).toBe(4)
  })
})

describe('chart labels', () => {
  it('drops the fainter of two overlapping labels', async () => {
    const { placeLabels } = await import('../src/components/SkyChart.jsx')
    const stars = [{ name: 'Betelgeuse', mag: 0.5, x: 0, y: 0 }, { name: 'Aldebaran', mag: 0.85, x: 30, y: 2 }, { name: 'Vega', mag: 0.03, x: 200, y: 200 }]
    const names = placeLabels(stars, (s) => ({ x: s.x, y: s.y }))
    expect([...names].sort()).toEqual(['Betelgeuse', 'Vega'])
  })
})
