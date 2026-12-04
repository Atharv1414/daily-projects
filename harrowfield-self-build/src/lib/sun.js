// Solar position from the NOAA low-precision formulas (good to about 0.1°, plenty for a shadow study).
const RAD = Math.PI / 180
const mod = (a, n) => ((a % n) + n) % n

/** Sun elevation and azimuth (degrees, azimuth clockwise from true north) for a UTC instant. */
export function solarPosition(date, lat, lon) {
  const n = date.getTime() / 86_400_000 + 2_440_587.5 - 2_451_545.0
  const L = mod(280.46 + 0.9856474 * n, 360)
  const g = mod(357.528 + 0.9856003 * n, 360) * RAD
  const lambda = (L + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * RAD
  const eps = (23.439 - 0.0000004 * n) * RAD
  const ra = Math.atan2(Math.cos(eps) * Math.sin(lambda), Math.cos(lambda))
  const dec = Math.asin(Math.sin(eps) * Math.sin(lambda))
  const gmst = mod(18.697374558 + 24.06570982441908 * n, 24)
  const hourAngle = (mod(gmst * 15 + lon, 360) * RAD) - ra
  const phi = lat * RAD
  const elevation = Math.asin(Math.sin(phi) * Math.sin(dec) + Math.cos(phi) * Math.cos(dec) * Math.cos(hourAngle))
  const azimuth = Math.atan2(Math.sin(hourAngle), Math.cos(hourAngle) * Math.sin(phi) - Math.tan(dec) * Math.cos(phi)) / RAD + 180
  return { elevation: elevation / RAD, azimuth: mod(azimuth, 360), declination: dec / RAD }
}

const londonParts = new Intl.DateTimeFormat('en-GB', {
  timeZone: 'Europe/London', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})

/** Minutes UK clocks are ahead of UTC at an instant: 0 in GMT, 60 in BST. */
export function londonOffsetMinutes(instant) {
  const p = Object.fromEntries(londonParts.formatToParts(instant).map((x) => [x.type, x.value]))
  const asUtc = Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour, +p.minute)
  return Math.round((asUtc - Math.floor(instant.getTime() / 60_000) * 60_000) / 60_000)
}

/** The UTC instant for a UK wall-clock time on a calendar day (month 1–12). */
export function ukTime(year, month, day, minutes) {
  const guess = new Date(Date.UTC(year, month - 1, day, 0, minutes))
  return new Date(guess.getTime() - londonOffsetMinutes(guess) * 60_000)
}

/** Day of year (1–366) to a month and day in a given year. */
export function fromDayOfYear(year, dayOfYear) {
  const d = new Date(Date.UTC(year, 0, dayOfYear))
  return { month: d.getUTCMonth() + 1, day: d.getUTCDate() }
}

export function dayOfYear(month, day, year = 2027) {
  return Math.round((Date.UTC(year, month - 1, day) - Date.UTC(year, 0, 0)) / 86_400_000)
}

/** Sunrise and sunset as UK clock minutes, found by stepping the elevation through the horizon (−0.833° for refraction). */
export function sunTimes(year, month, day, lat, lon) {
  const horizon = -0.833
  let rise = null
  let set = null
  let previous = solarPosition(ukTime(year, month, day, 0), lat, lon).elevation
  for (let m = 1; m <= 1440; m += 1) {
    const e = solarPosition(ukTime(year, month, day, m), lat, lon).elevation
    if (previous < horizon && e >= horizon && rise === null) rise = m
    if (previous >= horizon && e < horizon) set = m
    previous = e
  }
  return { rise, set }
}

export function formatClock(minutes) {
  const h = Math.floor(minutes / 60)
  const m = Math.round(minutes % 60)
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}
