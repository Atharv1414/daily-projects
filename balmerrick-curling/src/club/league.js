/*
 * The Tuesday league. `ends` holds one number for each end: positive if the first team scored, negative if the
 * second did, 0 for a blank. `hammer` is who threw last in the first end.
 */
export const TEAMS = {
  gow: 'Gow', mcara: 'McAra', petrie: 'Petrie', singh: 'Singh', lowden: 'Lowden', baxter: 'Baxter',
}

export const GAMES = [
  { date: '2026-11-03', a: 'gow', b: 'petrie', hammer: 'a', ends: [2, -1, 0, 1, -2, 1, -1, 2] },
  { date: '2026-11-03', a: 'mcara', b: 'singh', hammer: 'b', ends: [-1, 1, -2, 2, 1, -1, -1, 1] },
  { date: '2026-11-03', a: 'lowden', b: 'baxter', hammer: 'a', ends: [0, 1, -3, 1, -1, 2, -2, 1] },
  { date: '2026-11-17', a: 'gow', b: 'mcara', hammer: 'b', ends: [-2, 1, 1, -1, 3, 0, -1, 1] },
  { date: '2026-11-17', a: 'petrie', b: 'baxter', hammer: 'a', ends: [1, -2, 2, 1, -1, 1, -1, 0] },
  { date: '2026-11-17', a: 'singh', b: 'lowden', hammer: 'b', ends: [1, 1, -2, 3, -1, 0, 2, -1] },
  { date: '2026-12-01', a: 'baxter', b: 'gow', hammer: 'a', ends: [2, -1, 1, -2, 0, -2, 1, -1] },
  { date: '2026-12-01', a: 'lowden', b: 'mcara', hammer: 'a', ends: [1, -2, 1, -1, 2, -1, 1, -2] },
  { date: '2026-12-01', a: 'singh', b: 'petrie', hammer: 'b', ends: [-1, 2, -1, 0, 1, -2, 2, 1] },
  { date: '2026-12-15', a: 'singh', b: 'gow', hammer: 'a', ends: [1, -3, 2, 0, -1, 2, -1, 0] },
  { date: '2026-12-15', a: 'mcara', b: 'baxter', hammer: 'a', ends: [2, 1, -1, 2, -2, 1, 0, -1] },
  { date: '2026-12-15', a: 'petrie', b: 'lowden', hammer: 'b', ends: [-2, 1, 1, -1, 2, -1, 1, 1] },
]

export const FIXTURES = [
  { date: '2027-01-12', games: [['gow', 'lowden'], ['mcara', 'petrie'], ['singh', 'baxter']] },
  { date: '2027-01-26', games: [['petrie', 'gow'], ['singh', 'mcara'], ['baxter', 'lowden']] },
]

export const total = (game, side) => game.ends.reduce((sum, n) => sum + Math.max(0, side === 'a' ? n : -n), 0)

/**
 * Who had the last stone in each end. Scoring hands it to the other team. A blank end keeps it, which is why a team
 * that could only score one will sometimes throw its last stone away on purpose.
 */
export function hammers(game) {
  let holder = game.hammer
  return game.ends.map((n) => {
    const now = holder
    if (n !== 0) holder = n > 0 ? 'b' : 'a'
    return now
  })
}

export function table(games = GAMES) {
  const rows = Object.fromEntries(Object.entries(TEAMS).map(([id, name]) => [id, {
    id, name, played: 0, won: 0, drawn: 0, lost: 0, points: 0, ends: 0, shots: 0, against: 0, hammerEnds: 0, twos: 0, steals: 0,
  }]))
  for (const game of games) {
    const last = hammers(game)
    for (const [side, other] of [['a', 'b'], ['b', 'a']]) {
      const row = rows[game[side]]
      const [own, theirs] = [total(game, side), total(game, other)]
      row.played += 1
      row.shots += own
      row.against += theirs
      if (own > theirs) { row.won += 1; row.points += 2 } else if (own === theirs) { row.drawn += 1; row.points += 1 } else row.lost += 1
      game.ends.forEach((n, i) => {
        const scored = side === 'a' ? n : -n
        if (scored > 0) row.ends += 1
        if (last[i] === side) {
          row.hammerEnds += 1
          if (scored >= 2) row.twos += 1
        } else if (scored > 0) row.steals += 1
      })
    }
  }
  return Object.values(rows).sort((x, y) => y.points - x.points || y.ends - x.ends || (y.shots - y.against) - (x.shots - x.against) || x.name.localeCompare(y.name))
}

/**
 * A club scoreboard is read backwards: the middle row is the score, and the number hung beside it is the end in
 * which a team reached it. So each team's row is a list of ends, placed at its running total.
 */
export function board(game) {
  const reach = { a: {}, b: {} }
  const running = { a: 0, b: 0 }
  game.ends.forEach((n, i) => {
    if (n === 0) return
    const side = n > 0 ? 'a' : 'b'
    running[side] += Math.abs(n)
    reach[side][running[side]] = i + 1
  })
  return { ...reach, highest: Math.max(8, running.a, running.b), blanks: game.ends.flatMap((n, i) => (n === 0 ? [i + 1] : [])) }
}
