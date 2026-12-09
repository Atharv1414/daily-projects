import { CIRCUITS, GRADES, gradeRank, problemById } from './wall.js'

/** A tick: one problem climbed (or tried) on one day. Kept on this device only. */
export const KINDS = [
  { id: 'flash', label: 'Flash', help: 'first go, no falls' },
  { id: 'send', label: 'Sent', help: 'topped it after some goes' },
  { id: 'project', label: 'Project', help: 'still working on it' },
]

const KEY = 'tallowmill-logbook-v1'

export function loadTicks(storage = globalThis.localStorage) {
  try {
    const raw = storage?.getItem(KEY)
    const parsed = raw ? JSON.parse(raw) : []
    // Drop anything malformed or for a problem that has since been stripped from the wall.
    return Array.isArray(parsed) ? parsed.filter((t) => t && problemById(t.problem) && KINDS.some((k) => k.id === t.kind) && /^\d{4}-\d{2}-\d{2}$/.test(t.date)) : []
  } catch {
    return []
  }
}

export function saveTicks(ticks, storage = globalThis.localStorage) {
  try {
    storage?.setItem(KEY, JSON.stringify(ticks))
    return true
  } catch {
    return false // private browsing or storage full: the page keeps working, it just will not remember
  }
}

/**
 * Adds a tick. One tick per problem per day: logging the same problem again that day replaces it,
 * so "project" can become "send" without double counting.
 */
export function addTick(ticks, { problem, kind, date }) {
  if (!problemById(problem)) throw new Error(`Unknown problem ${problem}`)
  if (!KINDS.some((k) => k.id === kind)) throw new Error(`Unknown tick kind ${kind}`)
  const rest = ticks.filter((t) => !(t.problem === problem && t.date === date))
  return [...rest, { problem, kind, date }].sort((a, b) => (a.date === b.date ? a.problem.localeCompare(b.problem) : b.date.localeCompare(a.date)))
}

export const removeTick = (ticks, { problem, date }) => ticks.filter((t) => !(t.problem === problem && t.date === date))

/** Best result per problem: a flash beats a send beats a project, whatever day it happened. */
export function bestPerProblem(ticks) {
  const order = { flash: 0, send: 1, project: 2 }
  const best = new Map()
  for (const t of ticks) {
    const current = best.get(t.problem)
    if (!current || order[t.kind] < order[current.kind] || (order[t.kind] === order[current.kind] && t.date < current.date)) best.set(t.problem, t)
  }
  return [...best.values()]
}

/** Counts of sends (flashes included) per grade, hardest first: the classic grade pyramid. */
export function pyramid(ticks) {
  const sends = bestPerProblem(ticks).filter((t) => t.kind !== 'project')
  const rows = GRADES.map((grade) => {
    const these = sends.filter((t) => problemById(t.problem).grade === grade)
    return { grade, sends: these.length, flashes: these.filter((t) => t.kind === 'flash').length }
  })
  return rows.reverse()
}

export function summary(ticks) {
  const best = bestPerProblem(ticks)
  const sends = best.filter((t) => t.kind !== 'project')
  const hardest = sends.map((t) => problemById(t.problem)).sort((a, b) => gradeRank(b.grade) - gradeRank(a.grade))[0] ?? null
  const byCircuit = Object.fromEntries(CIRCUITS.map((c) => [c.id, sends.filter((t) => problemById(t.problem).circuit === c.id).length]))
  return {
    sessions: new Set(ticks.map((t) => t.date)).size,
    sends: sends.length,
    flashes: sends.filter((t) => t.kind === 'flash').length,
    projects: best.filter((t) => t.kind === 'project').length,
    hardest,
    byCircuit,
  }
}

/** CSV export so a climber can take their history elsewhere. Quotes every text field. */
export function toCsv(ticks) {
  const q = (s) => `"${String(s).replaceAll('"', '""')}"`
  const lines = ['date,problem,name,grade,circuit,result']
  for (const t of ticks) {
    const p = problemById(t.problem)
    lines.push([t.date, t.problem, q(p.name), p.grade, p.circuit, t.kind].join(','))
  }
  return `${lines.join('\n')}\n`
}
