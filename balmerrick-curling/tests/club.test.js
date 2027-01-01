import { describe, expect, it } from 'vitest'
import { board, FIXTURES, GAMES, hammers, table, TEAMS, total } from '../src/club/league.js'
import { placesLeft, price, problems, reference, sessions, today } from '../src/club/sessions.js'

describe('the league', () => {
  const rows = table()
  it('adds up', () => {
    expect(rows.reduce((n, r) => n + r.points, 0)).toBe(GAMES.length * 2)
    expect(rows.reduce((n, r) => n + r.shots, 0)).toBe(rows.reduce((n, r) => n + r.against, 0))
    for (const r of rows) expect(r.won + r.drawn + r.lost).toBe(r.played)
  })
  it('is in order, with ends won deciding between teams on equal points', () => {
    const games = [
      { a: 'gow', b: 'singh', hammer: 'a', ends: [3, -1, -1] },
      { a: 'petrie', b: 'baxter', hammer: 'a', ends: [1, 1, -1] },
    ]
    expect(table(games).slice(0, 2).map((r) => r.id)).toEqual(['petrie', 'gow'])
  })
  it('passes the last stone to whoever did not score, and keeps it after a blank', () => {
    expect(hammers({ hammer: 'a', ends: [2, 0, -1, -1, 1] })).toEqual(['a', 'b', 'b', 'a', 'a'])
  })
  it('counts a steal only for the team without the last stone', () => {
    const [singh, gow] = ['singh', 'gow'].map((id) => table([{ a: 'singh', b: 'gow', hammer: 'a', ends: [-1, 2, 1] }]).find((r) => r.id === id))
    expect([gow.steals, singh.steals, singh.twos, singh.hammerEnds]).toEqual([1, 1, 1, 2])
  })
  it('hangs end numbers at the running score', () => {
    const b = board({ ends: [2, -1, 0, 1, -3] })
    expect(b.a).toEqual({ 2: 1, 3: 4 })
    expect(b.b).toEqual({ 1: 2, 4: 5 })
    expect(b.blanks).toEqual([3])
  })
  it('ends every board on the final score', () => {
    for (const g of GAMES) for (const side of ['a', 'b']) if (total(g, side)) expect(board(g)[side][total(g, side)]).toBeDefined()
  })
  it('never plays a team twice in a night, and plays every pair once', () => {
    const nights = [...new Set(GAMES.map((g) => g.date))].map((d) => GAMES.filter((g) => g.date === d).map((g) => [g.a, g.b]))
    for (const night of [...nights, ...FIXTURES.map((f) => f.games)]) expect(new Set(night.flat()).size).toBe(Object.keys(TEAMS).length)
    const pairs = [...GAMES.map((g) => [g.a, g.b]), ...FIXTURES[0].games].map((p) => p.toSorted().join())
    expect(new Set(pairs).size).toBe(15)
  })
})

describe('sessions', () => {
  it('runs on Wednesdays and weekends, from October to March, and not over Christmas', () => {
    const list = sessions('2026-12-20', 4).map((s) => s.date)
    expect(list).toEqual(['2026-12-23', '2026-12-27', '2026-12-30', '2027-01-03'])
    expect(sessions('2027-03-30', 2).map((s) => s.date)).toEqual(['2027-03-31', '2027-10-02'])
  })
  it('uses the date in Britain', () => {
    expect(today(new Date('2026-07-01T23:30:00Z'))).toBe('2026-07-02')
  })
  it('keeps the same number of places on every visit', () => {
    expect(placesLeft('2027-01-09')).toBe(placesLeft('2027-01-09'))
    for (const s of sessions('2027-01-01', 20)) expect(s.left).toBeGreaterThanOrEqual(0)
  })

  const from = '2027-01-01'
  const open = sessions(from, 8).find((s) => s.left >= 4)
  const good = { date: open.date, adults: '2', juniors: '1', way: 'stick', name: 'Ada', email: 'ada@example.com' }
  it('accepts a good booking, prices it and gives a steady reference', () => {
    expect(problems(good, from)).toEqual({})
    expect(price(good)).toBe(35)
    expect(reference(good)).toMatch(/^ICE-[A-Z]{5}$/)
    expect(reference({ ...good, email: ' ADA@example.com ' })).toBe(reference(good))
  })
  it.each([
    ['date', { date: '2027-01-04' }, /shown/],
    ['adults', { adults: '0' }, /over 18/],
    ['adults', { adults: '0', juniors: '0' }, /how many/],
    ['adults', { adults: '8', juniors: '3' }, /hire a sheet/],
    ['way', { way: '' }, /how you would like/],
    ['name', { name: '  ' }, /look out/],
    ['email', { email: 'ada@' }, /jo@example/],
  ])('explains what is wrong with the %s: %o', (key, change, words) => {
    expect(problems({ ...good, ...change }, from)[key]).toMatch(words)
  })
  it('says how many places are left when there are not enough', () => {
    const tight = sessions(from, 8).find((s) => s.left > 0 && s.left < 8)
    expect(problems({ ...good, date: tight.date, adults: '8', juniors: '0' }, from).date).toContain(`Only ${tight.left}`)
  })
})
