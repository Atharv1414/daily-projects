// The browser's copy of the firing and glaze models, held against the fixtures the
// Python model generated. If the two ever drift, these fail here and in pytest.

import cases from '@contract/firing-cases.json'
import library from '@contract/glaze-library.json'
import { describe, expect, it } from 'vitest'

import {
  coneEquivalent,
  coneForHeatwork,
  coneNumber,
  coneThresholds,
  cones,
  evaluate,
  heatworkOfRamp,
  suggestedProgramme,
  temperatureForCone,
} from '../src/lib/firing.js'
import { glazesById, glazesForCone, predictLayer } from '../src/lib/glazes.js'
import { decodeProgramme, encodeProgramme, readState, writeState } from '../src/lib/urlState.js'

const toSegments = (segments) =>
  segments.map((segment) => ({
    to: segment.to_c,
    rate: segment.rate_c_per_hour,
    hold: segment.hold_minutes,
  }))

describe('the firing model matches the API', () => {
  it.each(cases.cases)('$name', (testCase) => {
    const result = evaluate(toSegments(testCase.segments), {
      glazeFiring: testCase.glaze_firing,
    })
    expect(result.ok).toBe(true)
    expect(result.peakC).toBeCloseTo(testCase.expected.peak_c, 1)
    expect(result.totalMinutes).toBeCloseTo(testCase.expected.total_minutes, 1)
    expect(result.coneReached).toBe(testCase.expected.cone_reached)
    expect(result.coneEquivalent).toBeCloseTo(testCase.expected.cone_equivalent, 2)
    expect(result.coneMarginC).toBeCloseTo(testCase.expected.cone_margin_c, 1)
    expect(result.warnings.map((warning) => warning.code)).toEqual(testCase.expected.warnings)
  })

  it('calibrates every cone to the same heatwork as the API', () => {
    for (const [cone, threshold] of Object.entries(cases.cone_thresholds)) {
      expect(coneThresholds[cone] / threshold).toBeCloseTo(1, 6)
    }
  })

  it('needs the same peak at each ramp rate as the API', () => {
    for (const [cone, rates] of Object.entries(cases.peak_needed)) {
      for (const [rate, expected] of Object.entries(rates)) {
        expect(temperatureForCone(cone, Number(rate))).toBeCloseTo(expected, 1)
      }
    }
  })
})

describe('the firing model on its own terms', () => {
  it('lands the reference ramp exactly on its cone', () => {
    for (const cone of cones) {
      const result = evaluate([{ to: cone.temperature_c, rate: 60, hold: 0 }], { glazeFiring: false })
      expect(result.coneReached).toBe(cone.cone)
      expect(result.coneEquivalent).toBeCloseTo(coneNumber(cone.cone), 2)
    }
  })

  it('earns more heatwork from a hold than from nothing', () => {
    const plain = evaluate([{ to: 600, rate: 100, hold: 0 }, { to: 1200, rate: 60, hold: 0 }])
    const held = evaluate([{ to: 600, rate: 100, hold: 0 }, { to: 1200, rate: 60, hold: 120 }])
    expect(held.heatwork).toBeGreaterThan(plain.heatwork)
    expect(held.coneReached).toBe('6')
    expect(plain.coneReached).toBe('5')
  })

  it('warns about racing through the quartz inversion', () => {
    const result = evaluate([{ to: 600, rate: 250, hold: 0 }, { to: 1222, rate: 150, hold: 20 }])
    expect(result.warnings.map((warning) => warning.code)).toContain('quartz_inversion_rate')
    expect(result.warnings[0].segment).toBe(1)
  })

  it('warns when a glaze firing is not soaked', () => {
    const result = evaluate([{ to: 600, rate: 100, hold: 0 }, { to: 1222, rate: 60, hold: 0 }])
    expect(result.warnings.map((warning) => warning.code)).toContain('short_soak')
    const bisque = evaluate([{ to: 600, rate: 100, hold: 0 }, { to: 999, rate: 60, hold: 0 }], {
      glazeFiring: false,
    })
    expect(bisque.warnings.map((warning) => warning.code)).not.toContain('short_soak')
  })

  it.each([
    [[], 'at least one segment'],
    [[{ to: 1222, rate: 0, hold: 0 }], 'above zero'],
    [[{ to: 1222, rate: 900, hold: 0 }], "kiln's limit"],
    [[{ to: 1400, rate: 60, hold: 0 }], 'ceiling'],
    [[{ to: 900, rate: 60, hold: 0 }, { to: 600, rate: 60, hold: 0 }], 'downwards'],
    [[{ to: 1222, rate: 60, hold: 999 }], 'holds run'],
  ])('refuses a nonsense programme (%#)', (segments, message) => {
    const result = evaluate(segments)
    expect(result.ok).toBe(false)
    expect(result.error).toContain(message)
  })

  it('says so when no cone is reached', () => {
    const result = evaluate([{ to: 600, rate: 100, hold: 0 }, { to: 900, rate: 60, hold: 0 }])
    expect(result.coneReached).toBeNull()
    expect(coneForHeatwork(0)).toBeNull()
    expect(result.warnings.map((warning) => warning.code)).toContain('no_cone')
  })

  it('gives a studio programme that reaches its cone cleanly', () => {
    for (const cone of cones) {
      const result = evaluate(suggestedProgramme(cone.cone), { glazeFiring: true })
      expect(result.coneReached).toBe(cone.cone)
      expect(result.warnings).toHaveLength(0)
    }
  })

  it('contributes nothing below the floor or on a flat ramp', () => {
    expect(heatworkOfRamp(900, 900, 60)).toEqual({ heatwork: 0, minutes: 0 })
    expect(heatworkOfRamp(20, 400, 60).heatwork).toBe(0)
    expect(coneEquivalent(0)).toBeLessThan(coneNumber(cones[0].cone))
  })

  it('reads the low cones the way a potter writes them', () => {
    expect(coneNumber('06')).toBe(-6)
    expect(coneNumber('6')).toBe(6)
    expect(coneNumber('10')).toBe(10)
  })
})

describe('the glaze model matches the API', () => {
  it.each(library.layer_cases)('$under under $over at cone $cone', (testCase) => {
    const prediction = predictLayer(
      glazesById[testCase.under],
      glazesById[testCase.over],
      testCase.cone,
    )
    expect(prediction.verdict).toBe(testCase.expected.verdict)
    expect(prediction.finish).toBe(testCase.expected.finish)
    expect(prediction.colour).toBe(testCase.expected.colour)
    expect(prediction.runRisk).toBeCloseTo(testCase.expected.run_risk, 2)
    expect(prediction.crawlRisk).toBeCloseTo(testCase.expected.crawl_risk, 2)
    expect(prediction.notes).toEqual(testCase.expected.notes)
  })

  it('only offers glazes rated for the cone', () => {
    for (const glaze of glazesForCone('6')) expect(glaze.cones).toContain('6')
    expect(glazesForCone('6').length).toBeGreaterThan(10)
    expect(glazesForCone('10').some((glaze) => glaze.base === 'tenmoku')).toBe(true)
  })
})

describe('state in the address bar', () => {
  it('round-trips a programme', () => {
    const segments = [
      { to: 120, rate: 60, hold: 30 },
      { to: 1222, rate: 60, hold: 15 },
    ]
    expect(decodeProgramme(encodeProgramme(segments))).toEqual(segments)
  })

  it('clamps anything daft in a pasted link', () => {
    const decoded = decodeProgramme('9000-9000-9000')
    expect(decoded[0].to).toBeLessThanOrEqual(1300)
    expect(decoded[0].rate).toBeLessThanOrEqual(300)
    expect(decodeProgramme('rubbish')).toBeNull()
    expect(decodeProgramme('')).toBeNull()
  })

  it('reads a route, a cone and a pair of glazes', () => {
    const state = readState('#/glazes?cone=9&under=shino-none&over=tenmoku-red')
    expect(state).toMatchObject({ route: 'glazes', cone: '9', under: 'shino-none' })
    expect(readState('#/nowhere').route).toBe('studio')
    expect(writeState({ route: 'planner', cone: '6' })).toBe('#/planner?cone=6')
  })
})
