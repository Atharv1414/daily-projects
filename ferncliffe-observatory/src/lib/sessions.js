import { moon, moonPhase, night, sun, toHorizontal } from './astro.js'
import { addDays, eveningInstant, fromUk, isoDate, parseIsoDate } from './time.js'

export const CAPACITY = 24

/** Volunteers have Christmas and New Year off. */
export const CLOSED = ['12-24', '12-25', '12-26', '12-31', '01-01']

const THEMES = {
  deep: { title: 'Deep-sky night', blurb: 'A dark, moonless sky: galaxies, nebulae and star clusters through the 16-inch.' },
  moon: { title: 'Moon and planets night', blurb: 'A bright Moon washes out faint galaxies, so we turn to craters, mountains and the planets.' },
  light: { title: 'Twilight and planets', blurb: 'Light summer evenings: the Sun safely through a solar filter, then the first stars and planets.' },
}

/** Deterministic 0..1 from a string, so seeded "already booked" numbers are stable between visits. */
export function hash01(text) {
  let h = 2166136261
  for (const ch of text) {
    h ^= ch.charCodeAt(0)
    h = Math.imul(h, 16777619)
  }
  return ((h >>> 0) % 10000) / 10000
}

/**
 * Public evenings: every Friday and Saturday. Doors open once the sky is properly dark (the end of nautical
 * twilight, rounded up to the half hour, no earlier than 18:30 and no later than 22:00), and the theme follows
 * the Moon: if it is more than 40% lit and up during the session, faint galaxies are not worth queueing for.
 */
export function publicSessions(fromIso, weeks = 8) {
  const sessions = []
  for (let i = 0; i < weeks * 7; i += 1) {
    const iso = addDays(fromIso, i)
    if (isPublicEvening(iso)) sessions.push(sessionOn(iso))
  }
  return sessions
}

/** Fridays and Saturdays, except the Christmas and New Year closures. */
export function isPublicEvening(iso) {
  const p = parseIsoDate(iso)
  if (!p) return false
  const weekday = new Date(Date.UTC(p.year, p.month - 1, p.day)).getUTCDay()
  return (weekday === 5 || weekday === 6) && !CLOSED.includes(iso.slice(5))
}

export function sessionOn(iso) {
  const p = parseIsoDate(iso)
  if (!p) return null
  const noon = fromUk(p.year, p.month, p.day, 12, 0)
  const n = night(noon)
  const dusk = n.evening.nautical ?? n.evening.sunset
  const duskMinutes = Math.round((dusk.getTime() - noon.getTime()) / 60000)
  const startAfterNoon = Math.min(10 * 60, Math.max(6 * 60 + 30, Math.ceil(duskMinutes / 30) * 30))
  const start = eveningInstant(iso, startAfterNoon)
  const end = new Date(start.getTime() + 2 * 3600000)
  const mid = new Date(start.getTime() + 3600000)
  const phase = moonPhase(mid)
  const m = moon(mid)
  const moonUp = toHorizontal(m.ra, m.dec, mid).alt > 0
  const sunAlt = toHorizontal(sun(mid).ra, sun(mid).dec, mid).alt
  const themeKey = sunAlt > -12 ? 'light' : phase.illumination > 0.4 && moonUp ? 'moon' : 'deep'
  const booked = Math.floor(hash01(iso) * 0.85 * CAPACITY)
  return {
    id: iso,
    date: iso,
    start,
    end,
    startAfterNoon,
    theme: themeKey,
    ...THEMES[themeKey],
    moon: { ...phase, up: moonUp },
    booked,
    capacity: CAPACITY,
  }
}

export function spacesLeft(session, extraBooked = 0) {
  return Math.max(0, session.capacity - session.booked - extraBooked)
}

export const todayIso = (now = new Date()) => isoDate(now)
