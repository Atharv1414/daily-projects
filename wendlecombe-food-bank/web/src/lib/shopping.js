/**
 * The shareable shopping list lives in the address bar as ?list=sku,sku so a church or
 * school can send one link round. Unknown or duplicate SKUs are dropped.
 */
export function parseList(value, knownSkus) {
  if (!value) return []
  const seen = new Set()
  for (const sku of value.split(',')) {
    const clean = sku.trim()
    if (knownSkus.has(clean)) seen.add(clean)
  }
  return [...seen]
}

export function encodeList(skus) {
  return [...skus].sort().join(',')
}

export function toggle(list, sku) {
  return list.includes(sku) ? list.filter((s) => s !== sku) : [...list, sku]
}

/** Products worth asking for: items in categories the shelf says are urgent or low. */
export function suggestions(needs, items) {
  const wanted = new Map(needs.map((n, i) => [n.category, i]))
  return items
    .filter((item) => wanted.has(item.category))
    .sort((a, b) => wanted.get(a.category) - wanted.get(b.category) || a.name.localeCompare(b.name))
}
