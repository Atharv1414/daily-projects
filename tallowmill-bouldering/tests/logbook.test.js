import { describe, expect, it } from 'vitest'
import { addTick, bestPerProblem, loadTicks, pyramid, removeTick, saveTicks, summary, toCsv } from '../src/lib/logbook.js'
import { problemById } from '../src/lib/wall.js'

describe('logbook', () => {
  it('replaces a same-day tick rather than double counting', () => {
    let ticks = addTick([], { problem: 'SL-01', kind: 'project', date: '2026-12-08' })
    ticks = addTick(ticks, { problem: 'SL-01', kind: 'send', date: '2026-12-08' })
    expect(ticks).toEqual([{ problem: 'SL-01', kind: 'send', date: '2026-12-08' }])
  })

  it('keeps the best result per problem across days', () => {
    const ticks = [
      { problem: 'CV-08', kind: 'project', date: '2026-12-01' },
      { problem: 'CV-08', kind: 'send', date: '2026-12-05' },
      { problem: 'SL-02', kind: 'flash', date: '2026-12-05' },
    ]
    const best = bestPerProblem(ticks)
    expect(best.find((t) => t.problem === 'CV-08').kind).toBe('send')
    const s = summary(ticks)
    expect(s).toMatchObject({ sessions: 2, sends: 2, flashes: 1, projects: 0 })
    expect(s.hardest.id).toBe('CV-08')
  })

  it('builds a pyramid hardest first with flashes inside sends', () => {
    const ticks = [
      { problem: 'SL-01', kind: 'flash', date: '2026-12-05' },
      { problem: 'SL-02', kind: 'send', date: '2026-12-05' },
    ]
    const rows = pyramid(ticks)
    expect(rows[0].grade).toBe('7B+')
    const g = problemById('SL-01').grade
    const row = rows.find((r) => r.grade === g)
    expect(row.flashes).toBeLessThanOrEqual(row.sends)
    expect(rows.reduce((a, r) => a + r.sends, 0)).toBe(2)
  })

  it('rejects unknown problems and kinds', () => {
    expect(() => addTick([], { problem: 'XX-99', kind: 'send', date: '2026-12-05' })).toThrow()
    expect(() => addTick([], { problem: 'SL-01', kind: 'dabbed', date: '2026-12-05' })).toThrow()
  })

  it('survives corrupt or hostile storage', () => {
    localStorage.setItem('tallowmill-logbook-v1', '{not json')
    expect(loadTicks()).toEqual([])
    localStorage.setItem('tallowmill-logbook-v1', JSON.stringify([{ problem: 'SL-01', kind: 'send', date: '2026-12-05' }, { problem: 'GONE-1', kind: 'send', date: '2026-12-05' }, { problem: 'SL-02', kind: 'send', date: 'yesterday' }]))
    expect(loadTicks()).toHaveLength(1)
    const broken = { setItem() { throw new Error('QuotaExceeded') } }
    expect(saveTicks([], broken)).toBe(false)
  })

  it('round-trips through storage and removes ticks', () => {
    const ticks = addTick([], { problem: 'WV-01', kind: 'flash', date: '2026-12-09' })
    saveTicks(ticks)
    expect(loadTicks()).toEqual(ticks)
    expect(removeTick(ticks, { problem: 'WV-01', date: '2026-12-09' })).toEqual([])
  })

  it('exports CSV with quoted names', () => {
    const csv = toCsv([{ problem: 'SL-01', kind: 'send', date: '2026-12-05' }])
    expect(csv.split('\n')[0]).toBe('date,problem,name,grade,circuit,result')
    expect(csv).toContain('"Wick and Wax"')
  })
})
