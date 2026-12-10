/**
 * Lays out a family tree: time runs left to right, every line of descent that ends gets its own
 * row, and a parent sits in the middle of its children.
 */
export function layoutTree(batches) {
  const children = new Map()
  for (const b of batches) {
    if (!children.has(b.parent)) children.set(b.parent, [])
    children.get(b.parent).push(b)
  }
  const year = (b) => Number(b.harvested.slice(0, 4))
  const placed = new Map()
  let rows = 0
  const place = (batch) => {
    const below = (children.get(batch.id) ?? []).map(place)
    const row = below.length ? (below[0] + below.at(-1)) / 2 : rows++
    placed.set(batch.id, { ...batch, year: year(batch), row })
    return row
  }
  for (const founder of children.get(null) ?? []) place(founder)
  const nodes = batches.filter((b) => placed.has(b.id)).map((b) => placed.get(b.id))
  const years = nodes.map((n) => n.year)
  return {
    nodes,
    links: nodes.filter((n) => n.parent).map((n) => ({ from: placed.get(n.parent), to: n })),
    rows,
    firstYear: Math.min(...years),
    lastYear: Math.max(...years),
  }
}

/** Ids from a batch back to its founder. */
export function lineOf(batches, id) {
  const byId = new Map(batches.map((b) => [b.id, b]))
  const line = []
  for (let at = byId.get(id); at; at = byId.get(at.parent)) line.push(at.id)
  return line
}
