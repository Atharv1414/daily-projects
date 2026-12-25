import { CELLS, CENTRE, ENTRANCE, NEIGHBOURS, edge } from './geometry.js'

/** Cells that can be walked to from each cell, clockwise, given the set of open boundaries. */
export const waysFrom = (open) => NEIGHBOURS.map((list, cell) => list.filter((next) => open.has(edge(cell, next))))

/** Steps from a cell to every other; Infinity where there is no way. */
export function distancesFrom(ways, start) {
  const distance = Array(CELLS).fill(Infinity)
  distance[start] = 0
  const queue = [start]
  for (const cell of queue) {
    for (const next of ways[cell]) {
      if (distance[next] === Infinity) {
        distance[next] = distance[cell] + 1
        queue.push(next)
      }
    }
  }
  return distance
}

export const everywhereReachable = (ways) => distancesFrom(ways, CENTRE).every(Number.isFinite)

/** Whether two cells are joined. Stops as soon as it knows. */
export function joined(ways, a, b) {
  const seen = new Uint8Array(CELLS)
  seen[a] = 1
  const stack = [a]
  while (stack.length > 0) {
    for (const next of ways[stack.pop()]) {
      if (next === b) return true
      if (!seen[next]) {
        seen[next] = 1
        stack.push(next)
      }
    }
  }
  return false
}

/** Shortest route between two cells, both included. */
export function shortestRoute(ways, from = ENTRANCE, to = CENTRE) {
  const distance = distancesFrom(ways, to)
  if (distance[from] === Infinity) return []
  const route = [from]
  while (route.at(-1) !== to) {
    const here = route.at(-1)
    route.push(ways[here].find((next) => distance[next] === distance[here] - 1))
  }
  return route
}

/**
 * Walks with the right hand always on the hedge. It is the one rule everybody knows, and it only has to
 * work when the mound's hedge joins the outside one. Returns the route, or null when it brings you back
 * to where you started.
 */
export function rightHandRoute(ways, from = ENTRANCE, to = CENTRE) {
  const route = [from]
  // Coming in from outside is the same as coming from beyond the outer ring: right-hand choices start there.
  let cell = from
  let previous = null
  const seen = new Set()
  while (cell !== to) {
    const state = `${previous}>${cell}`
    if (seen.has(state)) return null
    seen.add(state)
    const next = turnRight(ways[cell], cell, previous)
    previous = cell
    cell = next
    route.push(cell)
  }
  return route
}

function turnRight(open, cell, previous) {
  const around = NEIGHBOURS[cell]
  // Facing away from where we came from, the right-hand side is the one just before it, going clockwise.
  // From outside, that is the clockwise neighbour, which is last in the list plus one.
  const back = previous === null ? around.length - 1 : around.indexOf(previous)
  for (let i = 1; i <= around.length; i++) {
    const next = around[(back - i + around.length) % around.length]
    if (open.includes(next)) return next
  }
  throw new Error(`Cell ${cell} is closed in`)
}

/**
 * Average steps to the mound for somebody who picks every turning at random, turning back included.
 * If h(c) is the answer from cell c, then h(c) = 1 + the average of h over the ways on, and h(mound) = 0.
 * That is a set of linear equations, solved here by elimination.
 */
export function randomWalkSteps(ways, from = ENTRANCE, to = CENTRE) {
  const size = CELLS
  const rows = ways.map((list, cell) => {
    const row = new Float64Array(size + 1)
    row[cell] = 1
    if (cell !== to) {
      for (const next of list) row[next] -= 1 / list.length
      row[size] = 1
    }
    return row
  })
  for (let col = 0; col < size; col++) {
    let pivot = col
    for (let r = col + 1; r < size; r++) if (Math.abs(rows[r][col]) > Math.abs(rows[pivot][col])) pivot = r
    ;[rows[col], rows[pivot]] = [rows[pivot], rows[col]]
    const lead = rows[col]
    for (let r = col + 1; r < size; r++) {
      const factor = rows[r][col] / lead[col]
      if (factor !== 0) for (let c = col; c <= size; c++) rows[r][c] -= factor * lead[c]
    }
  }
  const answer = new Float64Array(size)
  for (let r = size - 1; r >= 0; r--) {
    let sum = rows[r][size]
    for (let c = r + 1; c < size; c++) sum -= rows[r][c] * answer[c]
    answer[r] = sum / rows[r][r]
  }
  return answer[from]
}
