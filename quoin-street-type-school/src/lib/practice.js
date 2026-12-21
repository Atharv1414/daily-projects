import { LETTERS } from './lay.js'

/* Two drills. Both take the random source as an argument so that the tests can decide what comes up. */

export const ROUNDS = 10

export function pick(items, count, random = Math.random) {
  const pool = [...items]
  return Array.from({ length: Math.min(count, pool.length) }, () => pool.splice(Math.floor(random() * pool.length), 1)[0])
}

export const layDrill = (random) => pick(LETTERS, ROUNDS, random)

/** In the stick a letter is upside down, so these are the pairs that catch everybody. */
export const LOOKS_LIKE = { b: 'p', p: 'b', d: 'q', q: 'd', n: 'u', u: 'n' }

export function flipDrill(random = Math.random) {
  const letters = Object.keys(LOOKS_LIKE)
  const answers = []
  while (answers.length < ROUNDS) {
    const others = letters.filter((l) => l !== answers.at(-1))
    answers.push(others[Math.floor(random() * others.length)])
  }
  return answers
}

export function verdict(right) {
  if (right === ROUNDS) return 'A clean galley. We would let you near the good founts.'
  if (right >= 7) return 'Better than most people manage on their first day.'
  if (right >= 4) return 'About right for a first go. Your hands learn it before you do.'
  return 'Everybody starts here. Have another look at the case and try again.'
}

const KEY = 'quoin-street-best'
export function readBest(store = globalThis.localStorage) {
  try {
    const best = JSON.parse(store.getItem(KEY)) ?? {}
    return { lay: Number(best.lay) || 0, flip: Number(best.flip) || 0 }
  } catch {
    return { lay: 0, flip: 0 }
  }
}
export function keepBest(drill, right, store = globalThis.localStorage) {
  const best = readBest(store)
  if (right <= best[drill]) return best
  const next = { ...best, [drill]: right }
  try {
    store.setItem(KEY, JSON.stringify(next))
  } catch { /* private browsing: the score just is not kept */ }
  return next
}
