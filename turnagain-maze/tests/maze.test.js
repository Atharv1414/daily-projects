import { describe, expect, test } from 'vitest'
import { LEVELS, levelOf, mazeOn, shutGates } from '../src/maze/day.js'
import { CELLS, CENTRE, EDGES, ENTRANCE, NEIGHBOURS, OUTER, RINGS, boundary, cellAt, cellsOf, edge, placeOf, routeLine } from '../src/maze/geometry.js'
import { GATES, GATE_COUNT, HEDGES, PASSAGES } from '../src/maze/planting.js'
import { randomFrom, shuffled } from '../src/maze/random.js'
import { distancesFrom, everywhereReachable, randomWalkSteps, rightHandRoute, shortestRoute, waysFrom } from '../src/maze/solve.js'
import { addDays } from '../src/visit/calendar.js'

const YEAR = Array.from({ length: 120 }, (_, i) => addDays('2027-01-01', i * 3))

/** Every step of a route must go through an open boundary. */
const walkable = (ways, route) => route.every((cell, i) => i === 0 || ways[route[i - 1]].includes(cell))

describe('the disc', () => {
  test('cells and places convert both ways', () => {
    for (let cell = 0; cell < CELLS; cell++) expect(cellAt(placeOf(cell).ring, placeOf(cell).index)).toBe(cell)
  })

  test('being next to somebody works both ways', () => {
    NEIGHBOURS.forEach((list, cell) => list.forEach((next) => expect(NEIGHBOURS[next]).toContain(cell)))
  })

  test('the first and last cells of a ring touch', () => {
    expect(NEIGHBOURS[cellAt(4, 0)]).toContain(cellAt(4, 31))
  })

  test('only the way in is missing from the outside hedge', () => {
    expect(OUTER).toHaveLength(RINGS.at(-1) - 1)
    expect(OUTER.some((piece) => piece.cell === ENTRANCE)).toBe(false)
  })

  test('every boundary is drawn in a different place', () => {
    expect(new Set(EDGES.map(boundary)).size).toBe(EDGES.length)
  })

  test('a route curves with the ring, in the direction walked', () => {
    expect(routeLine([cellAt(4, 31), cellAt(4, 0)])).toMatch(/0 0 1 /)
    expect(routeLine([cellAt(4, 0), cellAt(4, 31)])).toMatch(/0 0 0 /)
    expect(routeLine([])).toBe('')
  })
})

describe('the planting', () => {
  test('hedges and passages account for every boundary once', () => {
    expect(HEDGES.length + PASSAGES.size).toBe(EDGES.length)
    expect(GATES).toHaveLength(GATE_COUNT)
    expect(GATES.every((name) => PASSAGES.has(name))).toBe(true)
  })

  test('everywhere can be reached with all gates open', () => {
    expect(everywhereReachable(waysFrom(PASSAGES))).toBe(true)
  })

  test('no path forks outwards two ways at once', () => {
    waysFrom(PASSAGES).forEach((ways, cell) => {
      if (cell === CENTRE) return
      expect(ways.filter((next) => placeOf(next).ring > placeOf(cell).ring).length).toBeLessThanOrEqual(1)
    })
  })
})

describe('a day', () => {
  test('is the same every time it is asked for', () => {
    const order = shuffled(GATES, randomFrom('x'))
    expect(shuffled(GATES, randomFrom('x'))).toEqual(order)
    expect(shuffled(GATES, randomFrom('y'))).not.toEqual(order)
    expect(mazeOn('2027-03-06')).toBe(mazeOn('2027-03-06'))
  })

  test('never seals anywhere off, all year', () => {
    for (const date of YEAR) {
      const maze = mazeOn(date)
      expect(everywhereReachable(maze.ways), date).toBe(true)
      expect([...maze.shut].some((name) => maze.open.has(name)), date).toBe(false)
      expect(walkable(maze.ways, maze.route), date).toBe(true)
    }
  })

  test('neighbouring days differ', () => {
    expect([...mazeOn('2027-03-06').shut].sort()).not.toEqual([...mazeOn('2027-03-07').shut].sort())
  })

  test('Sundays are harder than Wednesdays on average', () => {
    const average = (first) => Array.from({ length: 20 }, (_, i) => mazeOn(addDays(first, i * 7)).steps).reduce((a, b) => a + b) / 20
    expect(average('2027-01-03')).toBeGreaterThan(average('2027-01-06') * 1.6)
  })

  test('levels rise with the length of the way in', () => {
    expect([10, 32, 33, 50, 62, 63, 500].map((steps) => levelOf(steps).level)).toEqual([1, 1, 2, 3, 4, 5, 5])
    expect(LEVELS).toHaveLength(5)
  })

  test('the keeper skips a gate that would cut a path off', () => {
    const { open, shut, ways } = shutGates(GATES, GATES.length)
    expect(shut.length).toBeLessThan(GATES.length)
    expect(everywhereReachable(waysFrom(open))).toBe(true)
    expect(ways).toEqual(waysFrom(open))
  })

  test('shutting more gates never makes the way in shorter', () => {
    const order = shuffled(GATES, randomFrom('more'))
    const steps = Array.from({ length: 18 }, (_, n) => shortestRoute(waysFrom(shutGates(order, n).open)).length)
    expect(steps).toEqual([...steps].sort((a, b) => a - b))
  })
})

describe('ways of solving it', () => {
  /** A maze with exactly one way between any two places. */
  function tree(seed) {
    const random = randomFrom(seed)
    const open = new Set()
    const joined = Array.from({ length: CELLS }, (_, i) => i)
    const root = (i) => (joined[i] === i ? i : root(joined[i]))
    for (const name of shuffled(EDGES, random)) {
      const [a, b] = cellsOf(name).map(root)
      if (a !== b) {
        joined[a] = b
        open.add(name)
      }
    }
    return waysFrom(open)
  }

  test.each(['a', 'b', 'c', 'd'])('the right-hand rule always works when there are no loops (%s)', (seed) => {
    const ways = tree(seed)
    const route = rightHandRoute(ways)
    expect(route.at(-1)).toBe(CENTRE)
    expect(walkable(ways, route)).toBe(true)
    expect(route.length).toBeGreaterThanOrEqual(shortestRoute(ways).length)
  })

  test('the right-hand rule fails on about two days in three', () => {
    const failed = Array.from({ length: 365 }, (_, i) => mazeOn(addDays('2026-01-01', i))).filter((maze) => !maze.rightHand).length
    expect(failed / 365).toBeGreaterThan(0.58)
    expect(failed / 365).toBeLessThan(0.72)
  })

  test('distance is zero at home and Infinity through hedges', () => {
    const distance = distancesFrom(waysFrom(new Set([edge(CENTRE, 1)])), CENTRE)
    expect([distance[CENTRE], distance[1], distance[2]]).toEqual([0, 1, Infinity])
    expect(shortestRoute(waysFrom(new Set()))).toEqual([])
  })

  test('the random-walk sum agrees with actually walking at random', () => {
    const { ways } = mazeOn('2027-01-06')
    const random = randomFrom('drunk')
    let total = 0
    const walks = 3000
    for (let i = 0; i < walks; i++) {
      for (let cell = ENTRANCE; cell !== CENTRE; total++) cell = ways[cell][Math.floor(random() * ways[cell].length)]
    }
    const exact = randomWalkSteps(ways)
    expect(Math.abs(total / walks - exact) / exact).toBeLessThan(0.06)
  })
})
