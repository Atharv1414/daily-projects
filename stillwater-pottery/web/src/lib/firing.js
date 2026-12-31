// The heatwork model, in the browser.
//
// This is the same model as api/src/stillwater_api/firing.py, reading the same
// rulebook, and the two are held together by contract/firing-cases.json: both test
// suites assert the identical numbers for the identical programmes. The planner runs
// it locally so the graph moves while you drag, and the API stays the authority for
// anything that gets written down.

import rules from '@contract/kiln-rules.json'

export const RULES = rules
export const START_TEMPERATURE_C = 20
const KELVIN = 273.15

const { apparent_activation_energy_j_per_mol: EA, gas_constant_j_per_mol_k: R } = rules.heatwork
const FLOOR = rules.heatwork.floor_c
const STEP = rules.heatwork.step_minutes
const REFERENCE_RATE = rules.heatwork.reference_rate_c_per_hour

/** Heatwork earned by holding `minutes` at a temperature. Nothing below the floor. */
export function heatworkAt(temperatureC, minutes) {
  if (temperatureC <= FLOOR) return 0
  return Math.exp(-EA / (R * (temperatureC + KELVIN))) * minutes
}

/** Heatwork and minutes for a straight climb, integrated a minute at a time. */
export function heatworkOfRamp(fromC, toC, ratePerHour) {
  if (toC <= fromC) return { heatwork: 0, minutes: 0 }
  const minutes = ((toC - fromC) / ratePerHour) * 60
  let total = 0
  let elapsed = 0
  while (elapsed < minutes) {
    const slice = Math.min(STEP, minutes - elapsed)
    const midpoint = fromC + (ratePerHour / 60) * (elapsed + slice / 2)
    total += heatworkAt(midpoint, slice)
    elapsed += slice
  }
  return { heatwork: total, minutes }
}

/** Heatwork needed to bend each cone, from the reference ramp in the rulebook. */
export const coneThresholds = (() => {
  const thresholds = {}
  for (const cone of rules.cones) {
    thresholds[cone.cone] = heatworkOfRamp(FLOOR, cone.temperature_c, REFERENCE_RATE).heatwork
  }
  return thresholds
})()

/** "06" is minus six, "6" is six: the way a potter writes the low cones. */
export function coneNumber(name) {
  return name.startsWith('0') && name.length > 1 ? -Number(name.slice(1)) : Number(name)
}

export function coneForHeatwork(heatwork) {
  let reached = null
  for (const cone of rules.cones) {
    if (heatwork >= coneThresholds[cone.cone]) reached = cone.cone
    else break
  }
  return reached
}

/** Heatwork placed on the cone scale, interpolated in log heatwork. */
export function coneEquivalent(heatwork) {
  const ordered = rules.cones.map((cone) => [cone.cone, coneThresholds[cone.cone]])
  if (heatwork <= 0 || heatwork < ordered[0][1]) {
    return Math.round((coneNumber(ordered[0][0]) - 1) * 100) / 100
  }
  for (let i = 0; i < ordered.length - 1; i += 1) {
    const [lowName, lowPhi] = ordered[i]
    const [highName, highPhi] = ordered[i + 1]
    if (heatwork >= lowPhi && heatwork < highPhi) {
      const span = Math.log(highPhi) - Math.log(lowPhi)
      const share = span === 0 ? 0 : (Math.log(heatwork) - Math.log(lowPhi)) / span
      const low = coneNumber(lowName)
      return Math.round((low + share * (coneNumber(highName) - low)) * 100) / 100
    }
  }
  return coneNumber(ordered[ordered.length - 1][0])
}

/** What peak temperature a given ramp rate needs to bend a cone. */
export function temperatureForCone(coneName, ratePerHour) {
  const target = coneThresholds[coneName]
  if (target === undefined) return null
  let low = FLOOR + 1
  let high = rules.limits.max_peak_c + 100
  for (let i = 0; i < 60; i += 1) {
    const mid = (low + high) / 2
    if (heatworkOfRamp(FLOOR, mid, ratePerHour).heatwork < target) low = mid
    else high = mid
  }
  return Math.round(high * 10) / 10
}

/**
 * Runs a programme through the model.
 * Returns `{ ok: false, error }` rather than throwing: the planner shows the message
 * beside the segment that caused it.
 */
export function evaluate(segments, { glazeFiring = true } = {}) {
  const limits = rules.limits
  if (!segments.length) return { ok: false, error: 'A programme needs at least one segment.' }
  if (segments.length > limits.max_segments) {
    return { ok: false, error: `A programme may have at most ${limits.max_segments} segments.` }
  }

  const warnings = []
  let temperature = START_TEMPERATURE_C
  let heatwork = 0
  let minutes = 0
  const [inversionLow, inversionHigh] = limits.quartz_inversion_c
  const points = [{ minutes: 0, temperature }]

  for (let index = 0; index < segments.length; index += 1) {
    const segment = segments[index]
    const where = `Segment ${index + 1}`
    if (!(segment.rate > 0)) return { ok: false, error: `${where}: the ramp rate must be above zero.` }
    if (segment.rate > limits.max_rate_c_per_hour) {
      return { ok: false, error: `${where}: ${segment.rate} C/h is above the kiln's limit.` }
    }
    if (segment.to < temperature) {
      return { ok: false, error: `${where}: the programme may not go downwards.` }
    }
    if (segment.to > limits.max_peak_c) {
      return { ok: false, error: `${where}: ${segment.to} C is above the ${limits.max_peak_c} C ceiling.` }
    }
    if (segment.hold < 0 || segment.hold > limits.max_hold_minutes) {
      return { ok: false, error: `${where}: holds run from 0 to ${limits.max_hold_minutes} minutes.` }
    }

    const crosses = segment.to > inversionLow && temperature < inversionHigh
    if (crosses && segment.rate > limits.max_rate_through_inversion_c_per_hour) {
      warnings.push({
        code: 'quartz_inversion_rate',
        segment: index + 1,
        message: `${segment.rate} C/h through the quartz inversion (${inversionLow}–${inversionHigh} C); keep it under ${limits.max_rate_through_inversion_c_per_hour} C/h or thick work will crack.`,
      })
    }

    const ramp = heatworkOfRamp(temperature, segment.to, segment.rate)
    heatwork += ramp.heatwork
    minutes += ramp.minutes
    temperature = Math.max(temperature, segment.to)
    points.push({ minutes, temperature })

    if (segment.hold) {
      heatwork += heatworkAt(segment.to, segment.hold)
      minutes += segment.hold
      points.push({ minutes, temperature })
    }
  }

  const soak = segments[segments.length - 1].hold
  if (glazeFiring && soak < limits.min_soak_minutes_for_glaze) {
    warnings.push({
      code: 'short_soak',
      segment: segments.length,
      message: `A glaze firing wants at least ${limits.min_soak_minutes_for_glaze} minutes at the top for the melt to heal; this one holds ${soak}.`,
    })
  }
  const cone = coneForHeatwork(heatwork)
  if (cone === null) {
    warnings.push({
      code: 'no_cone',
      segment: null,
      message: 'This programme does not reach the coolest cone in the rulebook.',
    })
  }

  const needed = cone === null ? null : temperatureForCone(cone, segments[segments.length - 1].rate)
  return {
    ok: true,
    peakC: Math.round(temperature * 10) / 10,
    totalMinutes: Math.round(minutes * 10) / 10,
    totalHours: Math.round((minutes / 60) * 100) / 100,
    heatwork,
    coneEquivalent: coneEquivalent(heatwork),
    coneReached: cone,
    coneMarginC: needed === null ? 0 : Math.round((temperature - needed) * 10) / 10,
    soakMinutes: soak,
    warnings,
    points,
  }
}

/** A sensible starting programme for a cone. */
export function suggestedProgramme(coneName) {
  const cone = rules.cones.find((entry) => entry.cone === coneName) ?? rules.cones[0]
  const throughInversion = Math.min(rules.limits.max_rate_through_inversion_c_per_hour, 100)
  return [
    { to: 120, rate: 60, hold: 30 },
    { to: 600, rate: throughInversion, hold: 0 },
    { to: cone.temperature_c - 60, rate: 150, hold: 0 },
    { to: cone.temperature_c, rate: 60, hold: 15 },
  ]
}

export const cones = rules.cones
export const kilns = rules.kilns
export const limits = rules.limits
