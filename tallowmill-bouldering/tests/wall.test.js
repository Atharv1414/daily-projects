import { describe, expect, it } from 'vitest'
import { CIRCUITS, GRADES, LATEST_RESET, PROBLEMS, SECTIONS, circuitCounts, filterProblems, gradeRank, hash, isNew, rng } from '../src/lib/wall.js'

describe('wall data', () => {
  it('is deterministic and every problem is well formed', () => {
    expect(PROBLEMS).toHaveLength(51)
    expect(new Set(PROBLEMS.map((p) => p.id)).size).toBe(PROBLEMS.length)
    for (const p of PROBLEMS) {
      const section = SECTIONS.find((s) => s.id === p.section)
      const circuit = CIRCUITS.find((c) => c.id === p.circuit)
      expect(circuit.grades).toContain(p.grade)
      expect(p.holds.length).toBeGreaterThanOrEqual(5)
      for (const h of p.holds) {
        expect(h.x).toBeGreaterThanOrEqual(section.x0)
        expect(h.x).toBeLessThanOrEqual(section.x1)
      }
      // Holds climb upwards: the top hold is higher (smaller y) than the first start hold.
      expect(p.holds.at(-1).y).toBeLessThan(p.holds[0].y)
    }
  })

  it('seeded helpers are stable', () => {
    const a = rng(7)
    const b = rng(7)
    expect([a(), a(), a()]).toEqual([b(), b(), b()])
    expect(hash('tallow')).toBe(hash('tallow'))
    expect(hash('tallow')).not.toBe(hash('tallox'))
  })

  it('knows which problems are new', () => {
    expect(LATEST_RESET).toBe('2026-12-07')
    const fresh = PROBLEMS.filter(isNew)
    expect(new Set(fresh.map((p) => p.section))).toEqual(new Set(['wave', 'prow']))
  })

  it('filters by circuit, section, style, freshness and search together', () => {
    const blueCave = filterProblems(PROBLEMS, { circuit: 'blue', section: 'cave' })
    expect(blueCave.length).toBeGreaterThan(0)
    expect(blueCave.every((p) => p.circuit === 'blue' && p.section === 'cave')).toBe(true)
    expect(filterProblems(PROBLEMS, { q: 'sl-03' }).map((p) => p.id)).toEqual(['SL-03'])
    expect(filterProblems(PROBLEMS, { fresh: true }).every(isNew)).toBe(true)
    const crimpy = filterProblems(PROBLEMS, { style: 'crimps' })
    expect(crimpy.every((p) => p.styles.includes('crimps'))).toBe(true)
  })

  it('ignores unknown filter values instead of showing nothing', () => {
    expect(filterProblems(PROBLEMS, { circuit: 'tartan', section: 'basement' })).toHaveLength(PROBLEMS.length)
  })

  it('counts problems per circuit and ranks grades', () => {
    const counts = circuitCounts(PROBLEMS)
    expect(Object.values(counts).reduce((a, b) => a + b, 0)).toBe(PROBLEMS.length)
    expect(gradeRank('7B+')).toBe(GRADES.length - 1)
    expect(gradeRank('6A')).toBeLessThan(gradeRank('6A+'))
    expect(gradeRank('9A')).toBe(-1)
  })
})
