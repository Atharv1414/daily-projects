/** A small flat chart: one repeat of a motif. Colours come from CSS unless given. */
export default function MiniChart({ rows, ground, colour, centre }) {
  const width = rows[0].length
  const height = rows.length
  const path = (test) => rows.flatMap((row, y) => [...row].map((c, x) => (c === '#' && test(y) ? `M${x} ${y}h1v1h-1z` : ''))).join('')
  const middle = (y) => Math.abs(y - (height - 1) / 2) <= height / 6
  return (
    <svg className="mini-chart" viewBox={`0 0 ${width} ${height}`} style={{ aspectRatio: `${width} / ${height}` }} aria-hidden="true" shapeRendering="crispEdges">
      <rect width={width} height={height} style={{ fill: ground }} className="mini-chart__ground" />
      <path d={path((y) => !middle(y))} style={{ fill: colour }} className="mini-chart__ink" />
      <path d={path(middle)} style={{ fill: centre ?? colour }} className="mini-chart__ink" />
    </svg>
  )
}
