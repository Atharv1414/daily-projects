/**
 * A smooth elevation field for drawing Kelderby's contours, and a marching-squares pass
 * that turns it into contour segments. It is drawn only: prices use the surveyed place
 * heights in the contract, not this field.
 */
const HILLS = [
  // x, y, height (m), spread
  [410, 215, 92, 120], // Castle Hill
  [870, 235, 128, 190], // Ashby ridge
  [610, 235, 48, 140], // University and Infirmary shoulder
  [250, 110, 78, 130], // Hollin Grange
]

export function elevation(x, y) {
  let e = 4 + Math.max(0, (560 - y) * 0.015)
  for (const [hx, hy, h, s] of HILLS) {
    const d2 = (x - hx) ** 2 + (y - hy) ** 2
    e += h * Math.exp(-d2 / (2 * s * s))
  }
  return e
}

const lerp = (a, b, t) => a + (b - a) * t

/** Returns [{ level, segments: [[x1, y1, x2, y2], ...] }]. */
export function contours({ width = 1000, height = 700, step = 20, levels = [20, 40, 60, 80, 100, 120] } = {}) {
  const cols = Math.floor(width / step) + 1
  const rows = Math.floor(height / step) + 1
  const grid = []
  for (let j = 0; j < rows; j += 1) {
    const row = []
    for (let i = 0; i < cols; i += 1) row.push(elevation(i * step, j * step))
    grid.push(row)
  }
  return levels.map((level) => {
    const segments = []
    for (let j = 0; j < rows - 1; j += 1) {
      for (let i = 0; i < cols - 1; i += 1) {
        const x = i * step
        const y = j * step
        const v = [grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]]
        const corners = [[x, y], [x + step, y], [x + step, y + step], [x, y + step]]
        const points = []
        for (let k = 0; k < 4; k += 1) {
          const a = v[k]
          const b = v[(k + 1) % 4]
          if ((a < level) !== (b < level)) {
            const t = (level - a) / (b - a)
            const [ax, ay] = corners[k]
            const [bx, by] = corners[(k + 1) % 4]
            points.push([lerp(ax, bx, t), lerp(ay, by, t)])
          }
        }
        if (points.length === 2) segments.push([...points[0], ...points[1]])
        if (points.length === 4) segments.push([...points[0], ...points[1]], [...points[2], ...points[3]])
      }
    }
    return { level, segments }
  })
}
