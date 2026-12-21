import WIDTHS from './widths.json'

/*
 * Metal type, in numbers. One unit is 1/120 em. On a 12 point body that makes ten units a point, and the
 * thinnest space, a slip of copper, five units. Every width is a multiple of five, so any gap can be filled.
 */
export const EM = 120
export const STEP = 5
export const MEASURE = 20 * EM
export const LINES = 4

/** Spaces, widest first. The key is what a line stores; it always starts with "~" so it cannot be a letter. */
export const SPACES = {
  '~m': { width: 120, name: 'em quad', say: 'The square of the type. Fills the ends of short lines.' },
  '~n': { width: 60, name: 'en quad', say: 'Half an em.' },
  '~3': { width: 40, name: 'thick space', say: 'Three to the em. The ordinary space between words.' },
  '~4': { width: 30, name: 'mid space', say: 'Four to the em.' },
  '~5': { width: 25, name: 'thin space', say: 'About five to the em.' },
  '~b': { width: 10, name: 'brass', say: 'One point of brass.' },
  '~c': { width: 5, name: 'copper', say: 'Half a point of copper. The last thing in.' },
}

const COMMON = { e: 14, t: 10, a: 10, o: 10, i: 10, n: 10, s: 10, r: 9, h: 8, l: 8, d: 7, u: 6, c: 6, '.': 6, ',': 6, m: 5, f: 5, w: 5, y: 5, p: 5, g: 5, b: 4, "'": 4, '-': 4, '*': 4, v: 3, k: 3, '!': 3 }

export const isSpace = (token) => token.startsWith('~')
export const isSort = (token) => Object.hasOwn(WIDTHS, token)
export const isToken = (token) => isSort(token) || Object.hasOwn(SPACES, token)

export const widthOf = (token) => (isSpace(token) ? SPACES[token].width : WIDTHS[token])
export const lineWidth = (line) => line.reduce((sum, token) => sum + widthOf(token), 0)
export const slackOf = (line) => MEASURE - lineWidth(line)

/** How many of a letter the school's case holds. Spaces never run out. */
export function supply(token) {
  if (isSpace(token)) return Infinity
  if (COMMON[token]) return COMMON[token]
  return /[A-Z]/.test(token) ? 3 : /[0-9]/.test(token) ? 4 : 2
}

export const TOTAL_SORTS = Object.keys(WIDTHS).reduce((sum, token) => sum + supply(token), 0)

export function left(lines, token) {
  if (isSpace(token)) return Infinity
  return supply(token) - lines.flat().filter((t) => t === token).length
}

/** Why a piece cannot go in, or null when it can. */
export function refusal(lines, at, token) {
  if (!isToken(token)) return `There is no “${token}” in this case.`
  if (left(lines, token) < 1) return `Out of sorts: all ${supply(token)} of the “${token}” are already in use.`
  if (widthOf(token) > slackOf(lines[at])) return 'No room. Take something out, or start the next line.'
  return null
}

/** An empty line is filled with leading by whoever locks up the page, so only lines with type in them can be loose. */
export const isLoose = (line) => line.length > 0 && slackOf(line) !== 0
export const hasType = (line) => line.some(isSort)

export const readLine = (line) => line.map((t) => (isSpace(t) ? ' ' : t)).join('').replace(/ +/g, ' ').trim()

/** Splits typed text into pieces, dropping anything the case does not hold. A space becomes a thick space. */
export function fromText(text) {
  const tidy = text.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/[‘’]/g, "'").replace(/—/g, '–')
  return [...tidy].map((c) => (/\s/.test(c) ? '~3' : c)).filter(isToken)
}

/** Points, as a compositor would say it: "13½ points". */
export function points(units) {
  const whole = Math.floor(units / 10)
  const half = units % 10 >= 5
  if (whole === 0 && half) return 'half a point'
  return `${whole}${half ? '½' : ''} point${whole === 1 && !half ? '' : 's'}`
}
