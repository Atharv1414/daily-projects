import { describe, expect, it } from 'vitest'
import { PRESETS } from '../src/lib/design.js'
import { customMotif, longestFloat, mirror, MOTIFS, paint, resize, resolveMotif } from '../src/lib/motifs.js'
import { BALL, lightness, shade, SHADES, tone } from '../src/lib/yarn.js'
import { castOff, checkYoke, decreaseRound, planYoke, SIZES, yarnNeeded } from '../src/lib/yoke.js'

const base = PRESETS[0].design
const band = (motif, ground = 'squall', colour = 'fleece', centre = colour) => ({ motif, ground, colour, centre })

/** Follows a decrease instruction literally and returns [stitches used, stitches left]. */
function knit(text) {
  let used = 0
  let left = 0
  for (const [, plain, times] of text.matchAll(/\((?:k(\d+), )?k2tog\) (\d+) times/g)) {
    used += (Number(plain ?? 0) + 2) * Number(times)
    left += (Number(plain ?? 0) + 1) * Number(times)
  }
  return [used, left]
}

describe('motifs', () => {
  it.each(MOTIFS.map((m) => [m.name, m]))('%s is a proper rectangle in two colours', (_, m) => {
    expect(new Set(m.rows.map((r) => r.length))).toEqual(new Set([m.width]))
    expect(m.rows.join('')).toMatch(/^[#.]+$/)
    expect(m.rows.join('')).toContain('#')
  })

  it('counts a float across the join between repeats', () => {
    expect(longestFloat('..#..')).toBe(4)
    expect(longestFloat('#.#.')).toBe(1)
    expect(longestFloat('.....')).toBe(0)
    expect(longestFloat('####.')).toBe(4)
  })

  it('rebuilds a drawn motif from its id alone', () => {
    for (const m of MOTIFS) expect(resolveMotif(customMotif(m.rows).id).rows).toEqual(m.rows)
  })

  it.each(['x0h3_f', 'x25h3_f', 'x4h4_f', 'x4h4_zzzz', 'nope', '', undefined])('refuses the id %s', (id) => {
    expect(resolveMotif(id)).toBeUndefined()
  })

  it('paints, mirrors and resizes without losing what is drawn', () => {
    expect(paint(['..', '..'], 1, 0, true)).toEqual(['.#', '..'])
    expect(mirror(['#..#.'])).toEqual(['#...#'])
    expect(mirror(['#...'])).toEqual(['#..#'])
    expect(resize(['##', '#.'], 3, 3)).toEqual(['...', '##.', '#..'])
    expect(resize(['##', '#.'], 1, 99)[20]).toBe('#.')
  })
})

describe('decrease rounds', () => {
  it('can be followed stitch by stitch, for every count', () => {
    for (let from = 40; from <= 400; from += 7) {
      for (let to = Math.ceil(from / 2); to < from; to += 3) {
        expect(knit(decreaseRound(from, to)), `${from} to ${to}`).toEqual([from, to])
      }
    }
  })

  it('says so when there is nothing to do or too much', () => {
    expect(decreaseRound(100, 100)).toBe('Knit, no decreases.')
    expect(decreaseRound(100, 40)).toContain('over two rounds')
  })
})

describe('the yoke', () => {
  const every = PRESETS.flatMap((p) => SIZES.map((s) => [`${p.name} at ${s.chest} cm`, { ...p.design, size: s.id }]))

  it.each(every)('%s: every repeat fits and stitches only go down', (_, design) => {
    const plan = planYoke(design)
    expect(plan.perRound).toHaveLength(plan.rounds)
    plan.bands.forEach((b) => {
      expect(b.stitches % b.motif.width).toBe(0)
      expect(b.repeats * b.motif.width).toBe(b.stitches)
      expect(b.from - b.decrease).toBe(b.stitches)
    })
    plan.perRound.slice(1).forEach((r, i) => expect(r.stitches).toBeLessThanOrEqual(plan.perRound[i].stitches))
    expect(plan.perRound.at(-1).stitches).toBe(plan.neck)
  })

  it('starts each band on the round the pattern says', () => {
    const plan = planYoke(base)
    plan.bands.forEach((b) => {
      expect(plan.perRound[b.start - 1].row).toBe(b.motif.rows.at(-1))
      expect(plan.perRound[b.end - 1].row).toBe(b.motif.rows[0])
    })
  })

  it('grows with the chest and with a finer tension', () => {
    expect(castOff({ ...base, size: 8 }).base).toBeGreaterThan(castOff({ ...base, size: 1 }).base)
    expect(castOff({ ...base, stitches: 30 }).base).toBeGreaterThan(castOff({ ...base, stitches: 24 }).base)
    expect(castOff({ ...base, size: 4, stitches: 26, rounds: 32 })).toEqual({ base: 380, neck: 118, rounds: 77 })
  })

  it('is plain when there are no bands', () => {
    const plan = planYoke({ ...base, bands: [] })
    expect(plan.perRound.every((r) => r.colour === base.main && !r.row)).toBe(true)
    expect(checkYoke({ ...base, bands: [] }, plan)).toEqual([])
  })
})

describe('the checks', () => {
  const ids = (design) => checkYoke(design, planYoke(design)).map((c) => `${c.level}:${c.id}`)

  it('passes a yoke with nothing wrong', () => {
    expect(ids({ ...base, bands: [band('seed'), band('wave'), band('diamond')] })).toEqual([])
  })

  it('stops bands that are taller than the yoke', () => {
    expect(ids({ ...base, bands: Array(5).fill(band('star')) })[0]).toBe('stop:height')
  })

  it('stops a yoke with no room to narrow to the neck', () => {
    const design = { ...base, rounds: 33, bands: [band('star'), band('star'), band('star'), band('star')] }
    expect(planYoke(design).free).toBeLessThan(4)
    expect(ids(design)).toContain('stop:neck')
  })

  it('warns about long floats and shades that blur', () => {
    const own = customMotif(['#...........'])
    expect(ids({ ...base, bands: [band(own.id)] })).toContain('note:float')
    expect(ids({ ...base, bands: [band('seed', 'squall', 'peat')] })).toContain('note:contrast')
  })
})

describe('yarn', () => {
  it('keeps every starting yoke knittable', () => {
    for (const p of PRESETS) {
      expect(checkYoke(p.design, planYoke(p.design)).filter((c) => c.level === 'stop'), p.name).toEqual([])
    }
  })

  it('buys enough of every shade, with a tenth to spare', () => {
    for (const p of PRESETS) {
      const lines = yarnNeeded(p.design, planYoke(p.design))
      expect(lines[0].id).toBe(p.design.main)
      lines.forEach((l) => expect(l.balls * BALL.metres).toBeGreaterThanOrEqual((l.metres - 1) * 1.1))
      const used = new Set([p.design.main, ...p.design.bands.flatMap((b) => [b.ground, b.colour, b.centre])])
      expect(new Set(lines.map((l) => l.id))).toEqual(used)
    }
  })

  it('needs more wool for a bigger jumper', () => {
    const total = (size) => yarnNeeded({ ...base, size }, planYoke({ ...base, size })).reduce((n, l) => n + l.metres, 0)
    expect(total(8)).toBeGreaterThan(total(1) * 1.4)
  })

  it('measures lightness the way the eye does', () => {
    expect(lightness('#ffffff')).toBeCloseTo(100, 1)
    expect(lightness('#000000')).toBe(0)
    expect(lightness('#777777')).toBeCloseTo(50, 0)
    expect(lightness(shade('gorse').hex)).toBeGreaterThan(lightness(shade('madder').hex))
    expect(new Set(SHADES.map((s) => tone(s.hex)))).toEqual(new Set(['light', 'mid', 'dark']))
  })
})

describe('odd designs', () => {
  it('never breaks, whatever the size, tension and bands', () => {
    for (let i = 0; i < 3000; i += 1) {
      const pick = (n) => Math.floor(((i * 7919 + n * 104729) % 1000) / 1000 * n)
      const bands = Array.from({ length: i % 9 }, (_, j) => band(MOTIFS[(i * 3 + j * 5) % MOTIFS.length].id))
      const design = { size: 1 + (i % 8), stitches: 18 + pick(19), rounds: 20 + (i % 29), main: 'peat', bands }
      const plan = planYoke(design)
      expect(plan.perRound).toHaveLength(plan.rounds)
      expect(plan.perRound.every((r) => r.stitches > 0 && r.colour)).toBe(true)
      const stopped = checkYoke(design, plan).some((c) => c.level === 'stop')
      if (!stopped) expect(plan.perRound.at(-1).stitches).toBeLessThanOrEqual(Math.max(plan.neck, plan.top))
      expect(yarnNeeded(design, plan).every((l) => l.balls > 0)).toBe(true)
    }
  })
})
