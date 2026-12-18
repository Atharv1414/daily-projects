/**
 * A synthetic but plausible year of daily mean flows for a small Pennine river at a weir, in cubic metres per
 * second. Hydrological years run 1 October to 30 September, as the Environment Agency reports them.
 * Seeded, so the site, the tests and the README all see the same river.
 */

export function mulberry32(seed) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const DAY = 86_400_000

/** The 1 October that starts hydrological year `year` (e.g. 2025 → 1 Oct 2025 to 30 Sep 2026). */
export function yearStart(year) {
  return Date.UTC(year, 9, 1)
}

export function generateYear(year = 2025) {
  const rand = mulberry32(year * 7919)
  const start = yearStart(year)
  const days = Math.round((yearStart(year + 1) - start) / DAY)
  const flows = []
  let storm = 0
  for (let d = 0; d < days; d += 1) {
    // Baseflow peaks in mid-January and bottoms out in late July.
    const season = Math.cos((2 * Math.PI * (d - 105)) / days)
    const base = 1.35 + 1.05 * season
    const wet = season > 0 ? 0.16 : 0.07
    if (rand() < wet) storm += -Math.log(1 - rand()) * (season > 0 ? 4.2 : 2.4)
    storm *= 0.62 // recession: a spate falls away over a few days
    const noise = 1 + (rand() - 0.5) * 0.12
    const q = Math.max(0.22, (base + storm) * noise)
    flows.push({ date: new Date(start + d * DAY), q: Math.round(q * 100) / 100 })
  }
  return flows
}

/** Share of days on which flow was at least `q` (the y of a flow-duration curve). */
export function exceedance(flows, q) {
  if (flows.length === 0) return 0
  return flows.filter((f) => f.q >= q).length / flows.length
}

/** Qn: the flow exceeded on n% of days (Q95 is a low flow, Q10 a high one). */
export function qPercentile(flows, n) {
  const sorted = flows.map((f) => f.q).sort((a, b) => b - a)
  const i = Math.min(sorted.length - 1, Math.max(0, Math.round((n / 100) * (sorted.length - 1))))
  return sorted[i]
}

/** Points of the flow-duration curve, descending flow against % of time exceeded. */
export function durationCurve(flows, points = 60) {
  const sorted = flows.map((f) => f.q).sort((a, b) => b - a)
  return Array.from({ length: points }, (_, k) => {
    const p = k / (points - 1)
    return { p, q: sorted[Math.round(p * (sorted.length - 1))] }
  })
}

export function formatDay(date) {
  return new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(date)
}

export function isoDay(date) {
  return date.toISOString().slice(0, 10)
}
