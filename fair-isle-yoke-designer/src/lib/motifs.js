/** Motifs are charts: rows of '#' (pattern) and '.' (ground), top row first. Each row repeats round the yoke. */

/** An eight-point star with small diamonds in the corners, 18 stitches by 17 rounds. */
function star() {
  const rows = []
  for (let y = 8; y >= -8; y -= 1) {
    let row = ''
    for (let x = -9; x <= 8; x += 1) {
      const a = Math.abs(x)
      const b = Math.abs(y)
      const petal = (a >= 1 && b > a && b <= a + 4 && a <= 4) || (b >= 1 && a > b && a <= b + 4 && b <= 4)
      const corner = 9 - a + (8 - b) <= 2
      const edge = (b - a >= 7 && a <= 1) || (a - b >= 7 && b <= 1)
      const heart = b === 0 && a % 4 === 0 && a < 8
      row += petal || corner || edge || heart ? '#' : '.'
    }
    rows.push(row)
  }
  return rows
}

const RAW = [
  ['star', 'Harbour star', star()],
  ['boat', 'Sixern', [
    '......#.....',
    '.....##.....',
    '#....###...#',
    '....####....',
    '....#####...',
    '...######...',
    '.....#......',
    '#.#########.',
    '##.#######.#',
    '.#..#####..#',
    '..##.....##.',
  ]],
  ['diamond', 'Net', [
    '#.....',
    '##...#',
    '.##.##',
    '..###.',
    '.##.##',
    '##...#',
    '#.....',
  ]],
  ['fern', 'Bracken', [
    '#...#...',
    '##.#.##.',
    '.##.##..',
    '#.###.#.',
    '##.#.##.',
    '.##.##..',
    '..###...',
    '...#....',
    '...#...#',
  ]],
  ['anchor', 'Anchor', [
    '.....#....',
    '....#.#...',
    '.....#....',
    '#..#####..',
    '.....#....',
    '.#...#...#',
    '.##..#..##',
    '..##.#.##.',
    '...#####..',
    '.....#....',
  ]],
  ['wave', 'Lop', [
    '...#..',
    '..###.',
    '.##.##',
    '##...#',
    '#.....',
  ]],
  ['peak', 'Roofs', [
    '...#....',
    '..###...',
    '.##.##..',
    '##...##.',
    '#..#..##',
    '..###..#',
  ]],
  ['seed', 'Seeds', [
    '#...',
    '....',
    '..#.',
  ]],
  ['check', 'Creel', [
    '##..',
    '##..',
    '..##',
    '..##',
  ]],
  ['dash', 'Stitching', ['#.#.', '.#.#']],
]

export const LIMITS = { minWidth: 2, maxWidth: 24, minHeight: 1, maxHeight: 21 }

export const MOTIFS = RAW.map(([id, name, rows]) => ({ id, name, rows, width: rows[0].length, height: rows.length }))

const BY_ID = new Map(MOTIFS.map((m) => [m.id, m]))

export const motif = (id) => BY_ID.get(id)

/** A motif drawn by the visitor. Its id carries the whole chart, so a link is enough to share it. */
export function customMotif(rows) {
  const width = rows[0].length
  const height = rows.length
  const bits = rows.join('').replace(/#/g, '1').replace(/\./g, '0')
  const padded = bits.padEnd(Math.ceil(bits.length / 4) * 4, '0')
  const hex = padded.match(/.{4}/g).map((n) => parseInt(n, 2).toString(16)).join('')
  return { id: `x${width}h${height}_${hex}`, name: 'Your own', rows, width, height, custom: true }
}

/** Looks up a stock motif or rebuilds a custom one from its id. Returns undefined for nonsense. */
export function resolveMotif(id) {
  if (BY_ID.has(id)) return BY_ID.get(id)
  const found = /^x(\d{1,2})h(\d{1,2})_([0-9a-f]{1,126})$/.exec(id ?? '')
  if (!found) return undefined
  const [width, height] = [Number(found[1]), Number(found[2])]
  const inRange = width >= LIMITS.minWidth && width <= LIMITS.maxWidth && height >= LIMITS.minHeight && height <= LIMITS.maxHeight
  if (!inRange || found[3].length !== Math.ceil((width * height) / 4)) return undefined
  const bits = [...found[3]].map((c) => parseInt(c, 16).toString(2).padStart(4, '0')).join('')
  const rows = Array.from({ length: height }, (_, y) =>
    bits.slice(y * width, (y + 1) * width).replace(/1/g, '#').replace(/0/g, '.'))
  return customMotif(rows)
}

/** Crops or pads a chart on the right and at the top, keeping what is drawn. */
export function resize(rows, width, height) {
  const w = Math.min(LIMITS.maxWidth, Math.max(LIMITS.minWidth, width))
  const h = Math.min(LIMITS.maxHeight, Math.max(LIMITS.minHeight, height))
  const kept = rows.slice(-h).map((r) => r.slice(0, w).padEnd(w, '.'))
  return [...Array.from({ length: h - kept.length }, () => '.'.repeat(w)), ...kept]
}

export function paint(rows, x, y, on) {
  return rows.map((r, i) => (i === y ? r.slice(0, x) + (on ? '#' : '.') + r.slice(x + 1) : r))
}

/** Copies the left half onto the right. */
export const mirror = (rows) =>
  rows.map((r) => {
    const half = r.slice(0, Math.ceil(r.length / 2))
    return half + [...half.slice(0, Math.floor(r.length / 2))].reverse().join('')
  })

/**
 * The longest strand carried behind a row, in stitches. Rows repeat, so a run can carry on from
 * the end of one repeat into the next. A row in one colour carries nothing.
 */
export function longestFloat(row) {
  if (!row.includes('#') || !row.includes('.')) return 0
  let longest = 0
  let run = 0
  for (let i = 0; i < row.length * 2; i += 1) {
    run = i > 0 && row[i % row.length] === row[(i - 1) % row.length] ? run + 1 : 1
    longest = Math.max(longest, run)
  }
  return longest
}
