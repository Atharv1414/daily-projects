/** Allows `max` calls per key in each window. Kept in memory: there is one server. */
export function createLimit(max, windowMs, now = () => Date.now()) {
  const seen = new Map()
  return (key) => {
    const at = now()
    if (seen.size > 5000) for (const [k, v] of seen) if (v.until < at) seen.delete(k)
    const entry = seen.get(key)
    if (!entry || entry.until < at) {
      seen.set(key, { count: 1, until: at + windowMs })
      return true
    }
    entry.count += 1
    return entry.count <= max
  }
}
