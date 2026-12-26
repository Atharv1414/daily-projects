import { describe, expect, it } from 'vitest'
import { chartForAge, EXAMPLES, hear, margin, nudge, plain, readChart, SENTENCES, SOUNDS, thresholdAt, weightFor, writeChart } from '../src/lib/hearing.js'
import { gainsFor } from '../src/lib/sounds.js'

const perfect = [0, 0, 0, 0, 0, 0]

describe('sentences', () => {
  it('spell what they say', () => {
    expect(plain(SENTENCES.fish)).toBe('She said the fish shop shuts at six')
    expect(plain(SENTENCES.bus)).toBe('Is this the fifty bus')
    expect(plain(SENTENCES.tea)).toBe('Would you like two sugars')
  })
  it('only use sounds the model knows', () => {
    for (const words of Object.values(SENTENCES)) {
      for (const part of words.flat()) if (part.sound) expect(SOUNDS).toHaveProperty(part.sound)
    }
  })
})

describe('what gets through', () => {
  it('is everything, with perfect hearing in a quiet room', () => {
    const { total, heard, missing } = hear(SENTENCES.fish, perfect, { distance: 1, room: 'quiet' })
    expect([heard, missing]).toEqual([total, []])
  })
  it('loses the high quiet sounds first', () => {
    const { missing } = hear(SENTENCES.fish, chartForAge(70))
    expect(missing).toEqual(expect.arrayContaining(['s', 'f', 'th']))
    expect(missing).not.toContain('e')
  })
  it('never improves with age, distance or noise', () => {
    const heard = (age, place) => hear(SENTENCES.fish, chartForAge(age), place).heard
    for (let age = 20; age < 90; age += 1) expect(heard(age + 1)).toBeLessThanOrEqual(heard(age))
    for (let d = 1; d < 6; d += 1) expect(heard(60, { distance: d + 1 })).toBeLessThanOrEqual(heard(60, { distance: d }))
    expect(heard(50, { room: 'cafe' })).toBeLessThan(heard(50, { room: 'quiet' }))
  })
  it('uses whichever ear does better', () => {
    const deaf = Array(6).fill(110)
    const one = hear(SENTENCES.bus, [perfect, deaf])
    expect(one.heard).toBe(one.total)
    expect(hear(SENTENCES.bus, [deaf, deaf]).heard).toBe(0)
  })
  it('drops 6 dB when the distance doubles', () => {
    expect(margin('a', perfect, { distance: 1 }) - margin('a', perfect, { distance: 2 })).toBeCloseTo(6.02, 2)
  })
  it('shows a silent letter with the one before it', () => {
    const like = (chart) => hear(SENTENCES.tea, chart).words[2]
    expect(like(perfect).at(-1).weight).toBe(like(perfect).at(-2).weight)
    expect(like(Array(6).fill(110)).at(-1).weight).toBeNull()
  })
})

describe('the chart', () => {
  it('reads between the measured pitches on a logarithmic scale', () => {
    const chart = [0, 0, 0, 20, 40, 40]
    expect(thresholdAt(chart, 2000)).toBe(20)
    expect(thresholdAt(chart, 2000 * Math.SQRT2)).toBeCloseTo(30)
    expect(thresholdAt(chart, 100)).toBe(0)
    expect(thresholdAt(chart, 12000)).toBe(40)
  })
  it('matches the published curve at 78, where the sum is easy', () => {
    expect(chartForAge(78)).toEqual([11, 13, 14, 23, 45, 67])
  })
  it('survives the trip through the address', () => {
    for (const { right, left } of Object.values(EXAMPLES)) expect(readChart(`#${writeChart({ right, left })}`)).toEqual({ right, left })
  })
  it.each(['', '#r=1.2.3&l=1.2.3', '#r=a.b.c.d.e.f&l=0.0.0.0.0.0', '#r=0.0.0.0.0.0'])('ignores a damaged address: %s', (hash) => {
    expect(readChart(hash)).toBeNull()
  })
  it('keeps levels on the chart', () => {
    expect(readChart('#r=999.0.0.0.0.0&l=-50.0.0.0.0.0')).toEqual({ right: [110, 0, 0, 0, 0, 0], left: [-10, 0, 0, 0, 0, 0] })
    expect(nudge([110, 0, 0, 0, 0, 0], 0, 5)[0]).toBe(110)
  })
  it('turns loudness into weight, and silence into nothing', () => {
    expect(weightFor(0)).toBeNull()
    expect(weightFor(1)).toBeLessThan(200)
    expect(weightFor(60)).toBe(850)
  })
  it('takes the loss away from sounds, up to a limit', () => {
    expect(gainsFor([-10, 0, 20, 60, 90, 110]).map((g) => g + 0)).toEqual([0, 0, -20, -60, -60, -60])
  })
})
