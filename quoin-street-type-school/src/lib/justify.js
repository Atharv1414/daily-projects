import { SPACES, STEP, isSort, isSpace, lineWidth, slackOf } from './type.js'

const PIECES = Object.entries(SPACES).map(([token, { width }]) => ({ token, width }))
const best = [[]]

/**
 * The fewest spaces that fill a gap exactly, widest first. Taking the widest that fits each time is not always the
 * fewest (55 is a mid and a thin, not a thick, a brass and a copper), so this works up from nothing and remembers.
 */
export function fill(units) {
  if (units % STEP !== 0 || units < 0) throw new RangeError(`Cannot fill ${units} units`)
  const target = units / STEP
  for (let n = best.length; n <= target; n += 1) {
    let choice = null
    for (const { token, width } of PIECES) {
      const before = best[n - width / STEP]
      if (before && (!choice || before.length + 1 < choice.length)) choice = [token, ...before]
    }
    best[n] = choice
  }
  return [...best[target]].sort((a, b) => SPACES[b].width - SPACES[a].width)
}

/** The type in a line, without the spaces at either end. */
export function trim(line) {
  const first = line.findIndex(isSort)
  if (first < 0) return []
  return line.slice(first, line.findLastIndex(isSort) + 1)
}

/** Fills the right-hand end: ragged right. */
export function rangeLeft(line) {
  const type = trim(line)
  return [...type, ...fill(slackOf(type))]
}

/** Puts half the slack at each end. An odd half point goes to the right. */
export function centre(line) {
  const type = trim(line)
  const slack = slackOf(type)
  const before = Math.floor(slack / 2 / STEP) * STEP
  return [...fill(before), ...type, ...fill(slack - before)]
}

/** Shares the slack between the words so that both edges are straight. */
export function spread(line) {
  const type = trim(line)
  const words = []
  let word = []
  for (const token of type) {
    if (!isSpace(token)) word.push(token)
    else if (word.length) {
      words.push(word)
      word = []
    }
  }
  if (word.length) words.push(word)
  if (words.length < 2) return rangeLeft(line)

  const gaps = words.length - 1
  const steps = slackOf(words.flat()) / STEP
  const each = Math.floor(steps / gaps)
  const extra = steps - each * gaps
  return words.flatMap((w, i) => (i === gaps ? w : [...w, ...fill((each + (i < extra ? 1 : 0)) * STEP)]))
}

/** Spaces wider than this between words look like holes. */
export const WIDEST_GAP = 120

export function widestGap(line) {
  let widest = 0
  let run = []
  for (const token of trim(line)) {
    run = isSpace(token) ? [...run, token] : []
    widest = Math.max(widest, lineWidth(run))
  }
  return widest
}
