// Low-precision positional astronomy, written out so it can be tested and explained.
// Accuracy is a fraction of a degree for the Sun and planets and about a degree for the Moon,
// which is plenty for a sky chart drawn on a 400 px disc.

const RAD = Math.PI / 180
const DEG = 180 / Math.PI

export const FERNCLIFFE = { name: 'Ferncliffe Moor', lat: 53.79, lon: -2.04 }

export const norm360 = (d) => ((d % 360) + 360) % 360
const sin = (d) => Math.sin(d * RAD)
const cos = (d) => Math.cos(d * RAD)

/** Julian Date for a JavaScript Date (UTC). */
export function julianDate(date) {
  return date.getTime() / 86400000 + 2440587.5
}

/** Days since J2000.0 (2000-01-01 12:00 TT, ignoring the ~70 s TT-UT difference). */
export const daysSinceJ2000 = (date) => julianDate(date) - 2451545.0

/** Greenwich mean sidereal time in degrees. */
export function gmst(date) {
  const d = daysSinceJ2000(date)
  const t = d / 36525
  return norm360(280.46061837 + 360.98564736629 * d + 0.000387933 * t * t)
}

export const localSiderealTime = (date, lon) => norm360(gmst(date) + lon)

export const obliquity = (date) => 23.439291 - 0.0130042 * (daysSinceJ2000(date) / 36525)

/** Ecliptic longitude/latitude (degrees) to right ascension (degrees) and declination. */
export function eclipticToEquatorial(lambda, beta, date) {
  const e = obliquity(date)
  const ra = Math.atan2(sin(lambda) * cos(e) - Math.tan(beta * RAD) * sin(e), cos(lambda)) * DEG
  const dec = Math.asin(sin(beta) * cos(e) + cos(beta) * sin(e) * sin(lambda)) * DEG
  return { ra: norm360(ra), dec }
}

/** Altitude and azimuth (degrees; azimuth from north through east) for RA/Dec in degrees. */
export function toHorizontal(ra, dec, date, site = FERNCLIFFE) {
  const h = norm360(localSiderealTime(date, site.lon) - ra)
  const altRad = Math.asin(sin(site.lat) * sin(dec) + cos(site.lat) * cos(dec) * cos(h))
  const az = Math.atan2(-sin(h) * cos(dec), cos(site.lat) * sin(dec) - sin(site.lat) * cos(dec) * cos(h)) * DEG
  return { alt: altRad * DEG, az: norm360(az) }
}

/** The Sun: ecliptic longitude and equatorial position (Astronomical Almanac low-precision formula). */
export function sun(date) {
  const n = daysSinceJ2000(date)
  const L = norm360(280.46 + 0.9856474 * n)
  const g = norm360(357.528 + 0.9856003 * n)
  const lambda = norm360(L + 1.915 * sin(g) + 0.02 * sin(2 * g))
  return { lambda, ...eclipticToEquatorial(lambda, 0, date) }
}

/** The Moon: the main periodic terms of its longitude and latitude (good to about half a degree). */
export function moon(date) {
  const t = daysSinceJ2000(date) / 36525
  const lambda = norm360(
    218.32 + 481267.881 * t
      + 6.29 * sin(135.0 + 477198.87 * t)
      - 1.27 * sin(259.3 - 413335.36 * t)
      + 0.66 * sin(235.7 + 890534.22 * t)
      + 0.21 * sin(269.9 + 954397.74 * t)
      - 0.19 * sin(357.5 + 35999.05 * t)
      - 0.11 * sin(186.5 + 966404.03 * t),
  )
  const beta = 5.13 * sin(93.3 + 483202.02 * t)
    + 0.28 * sin(228.2 + 960400.89 * t)
    - 0.28 * sin(318.3 + 6003.15 * t)
    - 0.17 * sin(217.6 - 407332.21 * t)
  return { lambda, beta, ...eclipticToEquatorial(lambda, beta, date) }
}

/**
 * Moon phase from the Sun-Moon elongation. `age` is the fraction of the synodic month (0 new, 0.5 full),
 * `illumination` the lit fraction of the disc.
 */
export function moonPhase(date) {
  const s = sun(date)
  const m = moon(date)
  const elongation = norm360(m.lambda - s.lambda)
  const illumination = (1 - cos(elongation)) / 2
  const age = elongation / 360
  return { illumination, age, waxing: elongation < 180, name: phaseName(age) }
}

export function phaseName(age) {
  const names = ['New Moon', 'Waxing crescent', 'First quarter', 'Waxing gibbous', 'Full Moon', 'Waning gibbous', 'Last quarter', 'Waning crescent']
  return names[Math.floor(((age * 8) + 0.5) % 8)]
}

// Keplerian elements at J2000 and their rates per century (Standish, JPL "approximate positions of the planets").
// a (au), e, I, L, long. perihelion, long. node (degrees)
const ELEMENTS = {
  Mercury: [[0.38709927, 0.20563593, 7.00497902, 252.2503235, 77.45779628, 48.33076593], [0.00000037, 0.00001906, -0.00594749, 149472.67411175, 0.16047689, -0.12534081]],
  Venus: [[0.72333566, 0.00677672, 3.39467605, 181.9790995, 131.60246718, 76.67984255], [0.0000039, -0.00004107, -0.0007889, 58517.81538729, 0.00268329, -0.27769418]],
  Earth: [[1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0], [0.00000562, -0.00004392, -0.01294668, 35999.37244981, 0.32327364, 0.0]],
  Mars: [[1.52371034, 0.0933941, 1.84969142, -4.55343205, -23.94362959, 49.55953891], [0.00001847, 0.00007882, -0.00813131, 19140.30268499, 0.44441088, -0.29257343]],
  Jupiter: [[5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909], [-0.00011607, -0.00013253, -0.00183714, 3034.74612775, 0.21252668, 0.20469106]],
  Saturn: [[9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448], [-0.0012506, -0.00050991, 0.00193609, 1222.49362201, -0.41897216, -0.28867794]],
}

export const PLANETS = ['Mercury', 'Venus', 'Mars', 'Jupiter', 'Saturn']

function heliocentric(name, t) {
  const [base, rate] = ELEMENTS[name]
  const [a, e, I, L, wBar, node] = base.map((v, i) => v + rate[i] * t)
  const w = wBar - node
  const M = norm360(L - wBar)
  // Kepler's equation by Newton iteration (degrees).
  const eDeg = e * DEG
  let E = M + eDeg * sin(M)
  for (let i = 0; i < 8; i += 1) {
    const dE = (M - (E - eDeg * sin(E))) / (1 - e * cos(E))
    E += dE
    if (Math.abs(dE) < 1e-7) break
  }
  const xp = a * (cos(E) - e)
  const yp = a * Math.sqrt(1 - e * e) * sin(E)
  const x = (cos(w) * cos(node) - sin(w) * sin(node) * cos(I)) * xp + (-sin(w) * cos(node) - cos(w) * sin(node) * cos(I)) * yp
  const y = (cos(w) * sin(node) + sin(w) * cos(node) * cos(I)) * xp + (-sin(w) * sin(node) + cos(w) * cos(node) * cos(I)) * yp
  const z = sin(w) * sin(I) * xp + cos(w) * sin(I) * yp
  return { x, y, z }
}

/** Geocentric RA/Dec of a planet and its distance from Earth in au. */
export function planet(name, date) {
  const t = daysSinceJ2000(date) / 36525
  const p = heliocentric(name, t)
  const earth = heliocentric('Earth', t)
  const x = p.x - earth.x
  const y = p.y - earth.y
  const z = p.z - earth.z
  const distance = Math.sqrt(x * x + y * y + z * z)
  const lambda = norm360(Math.atan2(y, x) * DEG)
  const beta = Math.asin(z / distance) * DEG
  return { lambda, beta, distance, ...eclipticToEquatorial(lambda, beta, date) }
}

/** Angular separation in degrees between two RA/Dec positions. */
export function separation(a, b) {
  const c = sin(a.dec) * sin(b.dec) + cos(a.dec) * cos(b.dec) * cos(a.ra - b.ra)
  return Math.acos(Math.min(1, Math.max(-1, c))) * DEG
}

/**
 * Finds when the Sun crosses an altitude between two instants (it must cross exactly once, either way),
 * by bisection. Returns null if it does not cross.
 */
export function sunCrossing(from, to, altitude, site = FERNCLIFFE) {
  const f = (d) => toHorizontal(sun(d).ra, sun(d).dec, d, site).alt - altitude
  let a = from.getTime()
  let b = to.getTime()
  let fa = f(new Date(a))
  const fb = f(new Date(b))
  if (Math.sign(fa) === Math.sign(fb)) return null
  for (let i = 0; i < 40 && b - a > 1000; i += 1) {
    const m = (a + b) / 2
    const fm = f(new Date(m))
    if (Math.sign(fm) === Math.sign(fa)) {
      a = m
      fa = fm
    } else {
      b = m
    }
  }
  return new Date(Math.round((a + b) / 2))
}

/**
 * The night starting on the evening of `noon` (a Date at about local midday): sunset, the end of nautical and
 * astronomical twilight, and the matching morning times. Any of them may be null near midsummer, when the Sun
 * never gets 18° below the horizon in northern England.
 */
export function night(noon, site = FERNCLIFFE) {
  const midnight = sunLowest(noon, site)
  const nextNoon = new Date(noon.getTime() + 86400000)
  const find = (alt, a, b) => sunCrossing(a, b, alt, site)
  const evening = {
    sunset: find(-0.833, noon, midnight),
    nautical: find(-12, noon, midnight),
    astronomical: find(-18, noon, midnight),
  }
  const morning = {
    astronomical: find(-18, midnight, nextNoon),
    nautical: find(-12, midnight, nextNoon),
    sunrise: find(-0.833, midnight, nextNoon),
  }
  const darkHours = evening.astronomical && morning.astronomical ? (morning.astronomical - evening.astronomical) / 3600000 : 0
  return { evening, morning, darkHours, midnight }
}

function sunLowest(noon, site) {
  // Solar midnight: when the Sun's hour angle is 180°, found by stepping and refining.
  let best = null
  for (let m = 6 * 60; m <= 18 * 60; m += 10) {
    const d = new Date(noon.getTime() + m * 60000)
    const alt = toHorizontal(sun(d).ra, sun(d).dec, d, site).alt
    if (!best || alt < best.alt) best = { d, alt }
  }
  return best.d
}
