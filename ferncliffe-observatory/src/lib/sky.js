import { FERNCLIFFE, PLANETS, moon, moonPhase, night, planet, separation, sun, toHorizontal } from './astro.js'
import { CONSTELLATIONS, DEEP_SKY, STARS, starByName } from './catalogue.js'
import { fromUk, parseIsoDate } from './time.js'

const PLANET_MAG = { Mercury: -0.2, Venus: -4.2, Mars: 0.6, Jupiter: -2.3, Saturn: 0.8 }

/** What the sky looks like at an instant from the observatory: every object with altitude and azimuth. */
export function skyAt(date, site = FERNCLIFFE) {
  const sunEq = sun(date)
  const sunHz = toHorizontal(sunEq.ra, sunEq.dec, date, site)
  const moonEq = moon(date)
  const moonHz = toHorizontal(moonEq.ra, moonEq.dec, date, site)
  const phase = moonPhase(date)

  const stars = STARS.map((st) => ({ ...st, kind: 'star', ...toHorizontal(st.ra, st.dec, date, site) }))
  const planets = PLANETS.map((name) => {
    const p = planet(name, date)
    return { name, kind: 'planet', mag: PLANET_MAG[name], ra: p.ra, dec: p.dec, ...toHorizontal(p.ra, p.dec, date, site), fromSun: separation(p, sunEq) }
  })
  const moonlit = moonHz.alt > 0 && phase.illumination > 0.4
  const deepSky = DEEP_SKY.map((o) => {
    const hz = toHorizontal(o.ra, o.dec, date, site)
    return { ...o, ...hz, washedOut: o.dark && moonlit }
  })
  const lines = CONSTELLATIONS.map((c) => ({
    ...c,
    segments: c.lines.map(([a, b]) => [stars.find((x) => x.name === a), stars.find((x) => x.name === b)]),
  }))

  return {
    date,
    sun: { ...sunEq, ...sunHz },
    moon: { ...moonEq, ...moonHz, ...phase },
    stars,
    planets,
    deepSky,
    lines,
    darkness: darknessOf(sunHz.alt),
  }
}

export function darknessOf(sunAlt) {
  if (sunAlt > -0.833) return 'day'
  if (sunAlt > -6) return 'civil twilight'
  if (sunAlt > -12) return 'nautical twilight'
  if (sunAlt > -18) return 'astronomical twilight'
  return 'dark'
}

/** Stars you could see by eye given how dark it is: a limiting magnitude from twilight, moonlight and site. */
export function limitingMagnitude(sky, bortle = 3) {
  const site = 7.6 - 0.5 * bortle
  const twilight = { day: -2, 'civil twilight': 1, 'nautical twilight': 3, 'astronomical twilight': 5, dark: 99 }[sky.darkness]
  const moonPenalty = sky.moon.alt > 0 ? 1.6 * sky.moon.illumination : 0
  return Math.min(site - moonPenalty, twilight)
}

/** Visible objects worth pointing out, brightest first, for the list beside the chart. */
export function highlights(sky) {
  const up = (o) => o.alt > 5
  const items = [
    ...sky.planets.filter((p) => up(p) && p.fromSun > 12).map((p) => ({ ...p, label: p.name, detail: 'planet' })),
    ...(up(sky.moon) ? [{ name: 'Moon', kind: 'moon', alt: sky.moon.alt, az: sky.moon.az, mag: -12, label: 'Moon', detail: `${sky.moon.name}, ${Math.round(sky.moon.illumination * 100)}% lit` }] : []),
    ...sky.stars.filter((x) => up(x) && x.mag < 1.6).map((x) => ({ ...x, label: x.name, detail: `star in ${conName(x.con)}` })),
    ...sky.deepSky.filter((o) => o.alt > 15).map((o) => ({ ...o, label: o.name, mag: 4, detail: o.washedOut ? `${o.kind}, washed out by the Moon` : o.kind })),
  ]
  return items.sort((a, b) => a.mag - b.mag)
}

export function compass(az) {
  const points = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
  return points[Math.round(az / 45) % 8]
}

const CON = Object.fromEntries(CONSTELLATIONS.map((c) => [c.id, c.name.replace(/ \(.*\)$/, '')]))
const EXTRA = { CMi: 'Canis Minor', Sco: 'Scorpius', Vir: 'Virgo', PsA: 'Piscis Austrinus', UMi: 'Ursa Minor', Ari: 'Aries', Oph: 'Ophiuchus', CrB: 'Corona Borealis', Dra: 'Draco', Cet: 'Cetus' }
export const conName = (id) => CON[id] ?? EXTRA[id] ?? id

/** The night for a UK calendar date: sunset, darkness, the Moon at 21:00. */
export function nightSummary(iso, site = FERNCLIFFE) {
  const p = parseIsoDate(iso)
  const noon = fromUk(p.year, p.month, p.day, 12, 0)
  const n = night(noon, site)
  const nine = fromUk(p.year, p.month, p.day, 21, 0)
  return { ...n, moon: moonPhase(nine), moonAtNine: skyAt(nine, site).moon }
}

export { starByName }
