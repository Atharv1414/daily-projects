/*
 * Where everything lives. The lower case is drawn as two halves of eight columns, side by side on a wide screen and
 * one above the other on a phone. No box crosses the middle. Bigger boxes hold the letters English uses most.
 */
const LEFT = [
  ['&', 'b', 'b', 'c', 'c', 'd', 'd', 'j'],
  ['x', 'b', 'b', 'c', 'c', 'd', 'd', 'k'],
  ['q', 'l', 'l', 'm', 'm', 'n', 'n', 'z'],
  ['v', 'l', 'l', 'm', 'm', 'n', 'n', 'y'],
  ['w', 'u', 'u', 't', 't', '~3', '~3', 'p'],
  ['w', 'u', 'u', 't', 't', '~3', '~3', 'p'],
  ['~m', '~m', '~n', '~n', '~4', '~4', '~5', '~5'],
]
const RIGHT = [
  ['e', 'e', 'e', 'i', 'i', 's', 's', 'f'],
  ['e', 'e', 'e', 'i', 'i', 's', 's', 'f'],
  ['h', 'h', 'o', 'o', 'r', 'r', 'g', 'g'],
  ['h', 'h', 'o', 'o', 'r', 'r', ',', '.'],
  ['a', 'a', 'a', ':', ';', "'", '-', '!'],
  ['a', 'a', 'a', '?', '(', ')', '*', '/'],
  ['~b', '~b', '~c', '~c', '£', '£', '–', '+'],
]
export const HALF = LEFT[0].length

function boxes(grid, offset) {
  const found = new Map()
  grid.forEach((row, r) => row.forEach((token, c) => {
    const box = found.get(token) ?? { token, row: r + 1, column: c + 1 + offset, rows: 1, columns: 1 }
    box.rows = r + 2 - box.row
    box.columns = c + 2 + offset - box.column
    found.set(token, box)
  }))
  return [...found.values()]
}

export const LOWER = [...boxes(LEFT, 0), ...boxes(RIGHT, HALF)]

/** J and U come after Z. Printers' cases were laid out before English had them as separate letters. */
export const UPPER = [...'ABCDEFGHIKLMNOPQRSTVWXYZJU1234567890']

export const LETTERS = LOWER.map((b) => b.token).filter((t) => /^[a-z]$/.test(t))
