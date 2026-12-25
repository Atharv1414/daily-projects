import { describe, expect, test } from 'vitest'
import { mazeOn } from '../src/maze/day.js'
import { CENTRE, ENTRANCE } from '../src/maze/geometry.js'
import { advance, arrowsAt, decodeWalk, describe as say, encodeWalk, isDone, seenFrom, towards } from '../src/maze/walk.js'

const DATES = ['2026-12-27', '2027-01-02', '2027-05-05', '2027-08-14']

describe('arrow keys', () => {
  test.each(DATES)('every way on has an arrow of its own on %s', (date) => {
    const { ways } = mazeOn(date)
    ways.forEach((list, cell) => {
      if (cell !== CENTRE) expect(Object.values(arrowsAt(ways, cell)).sort()).toEqual([...list].sort())
    })
  })

  test('an arrow into a hedge goes nowhere', () => {
    const { ways } = mazeOn(DATES[0])
    const blocked = ['up', 'down', 'left', 'right'].filter((arrow) => towards(ways, ENTRANCE, arrow) === null)
    expect(blocked).toHaveLength(4 - ways[ENTRANCE].length)
  })
})

describe('walking', () => {
  const maze = mazeOn(DATES[0])

  test('one step at a time follows the shortest way to the mound', () => {
    let path = [ENTRANCE]
    for (const next of maze.route.slice(1)) path = advance(maze.ways, path, next, false)
    expect(path).toEqual(maze.route)
    expect(isDone(path)).toBe(true)
  })

  test('striding stops at a choice or a dead end', () => {
    const path = advance(maze.ways, [ENTRANCE], maze.ways[ENTRANCE][0], true)
    expect(path.length).toBeGreaterThan(2)
    const on = maze.ways[path.at(-1)].filter((cell) => cell !== path.at(-2))
    expect(on.length).not.toBe(1)
  })

  test('hedges cannot be walked through, and the walk ends at the mound', () => {
    expect(advance(maze.ways, [ENTRANCE], CENTRE, false)).toEqual([ENTRANCE])
    expect(advance(maze.ways, maze.route, maze.route.at(-2), false)).toBe(maze.route)
  })

  test('only ground that has been walked or looked at is seen', () => {
    const seen = seenFrom(maze.ways, [ENTRANCE])
    expect(seen.size).toBe(1 + maze.ways[ENTRANCE].length)
  })

  test('the walk is described by the arrows that work', () => {
    expect(say(maze.ways, [ENTRANCE])).toMatch(/^0 steps so far\. You can go /)
    expect(say(maze.ways, maze.route)).toBe(`You have reached the mound in ${maze.steps} steps.`)
    const end = maze.ways.findIndex((list, cell) => list.length === 1 && ![CENTRE, ENTRANCE].includes(cell))
    expect(say(maze.ways, [maze.ways[end][0], end])).toMatch(/^Dead end/)
  })
})

describe('shared walks', () => {
  const maze = mazeOn(DATES[1])

  test('survive being turned into a link and back', () => {
    expect(decodeWalk(maze.ways, encodeWalk(maze.route))).toEqual(maze.route)
  })

  test.each([[null], [''], ['abc'], ['9999'], ['1'], ['0'.repeat(5000)]])('nonsense is refused: %s', (text) => {
    expect(decodeWalk(maze.ways, text)).toBeNull()
  })

  test('a walk from another day is refused when a gate is in the way', () => {
    expect(decodeWalk(mazeOn(DATES[0]).ways, encodeWalk(maze.route))).toBeNull()
  })

  test('nothing may follow the mound', () => {
    expect(decodeWalk(maze.ways, `${encodeWalk(maze.route)}0`)).toBeNull()
  })
})
