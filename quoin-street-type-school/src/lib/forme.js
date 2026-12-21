import { LINES, MEASURE, fromText, isToken, left, lineWidth, widthOf } from './type.js'

/* The whole job as a web address, so that a proof can be sent to somebody. */

export const INKS = {
  blue: { name: 'Reflex blue', hex: '#17399a' },
  black: { name: 'Black', hex: '#16191f' },
  red: { name: 'Post red', hex: '#c8281e' },
  green: { name: 'Bottle green', hex: '#0f5a43' },
  yellow: { name: 'Process yellow', hex: '#ffc914' },
}
export const PAPERS = {
  white: { name: 'White wove', hex: '#fbfbf8' },
  sugar: { name: 'Blue sugar paper', hex: '#b9cbd9' },
  pink: { name: 'Pink newsprint', hex: '#f3bfb6' },
}
export const ORNAMENTS = { none: 'None', star: 'Star', ampersand: 'Ampersand', disc: 'Disc' }

export const DEFAULTS = { ink: 'blue', paper: 'white', ornament: 'none', second: 'yellow' }
export const emptyLines = () => Array.from({ length: LINES }, () => [])

export const writeLines = (lines) => lines.map((line) => line.join('')).join('|')

/** Reads lines from an address. Anything that could not have come from the bench is left out. */
export function readLines(text = '') {
  const lines = emptyLines()
  text.split('|').slice(0, LINES).forEach((part, at) => {
    for (const token of part.match(/~?./gu) ?? []) {
      if (isToken(token) && left(lines, token) > 0 && lineWidth(lines[at]) + widthOf(token) <= MEASURE) lines[at].push(token)
    }
  })
  return lines
}

export const readChoice = (options, value, fallback) => (Object.hasOwn(options, value ?? '') ? value : fallback)

export const readJob = (query) => ({
  lines: readLines(query.l),
  ink: readChoice(INKS, query.ink, DEFAULTS.ink),
  paper: readChoice(PAPERS, query.paper, DEFAULTS.paper),
  ornament: readChoice(ORNAMENTS, query.orn, DEFAULTS.ornament),
  second: readChoice(INKS, query.second, DEFAULTS.second),
})

export function writeJob({ lines, ink, paper, ornament, second }) {
  const text = writeLines(lines)
  return {
    l: /[^|]/.test(text) ? text : undefined,
    ink: ink === DEFAULTS.ink ? undefined : ink,
    paper: paper === DEFAULTS.paper ? undefined : paper,
    orn: ornament === DEFAULTS.ornament ? undefined : ornament,
    second: second === DEFAULTS.second ? undefined : second,
  }
}

/** As much of a phrase as fits on one line with the sorts there are. */
export function setName(text) {
  return readLines(fromText(text).join(''))[0]
}
