import { useCallback, useSyncExternalStore } from 'react'

const KEY = 'harrowfield:shortlist'
const listeners = new Set()

export function readShortlist() {
  try {
    const value = JSON.parse(window.localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(value) ? value.filter((n) => Number.isInteger(n)) : []
  } catch {
    return []
  }
}

let cache = null
const snapshot = () => {
  const next = readShortlist()
  if (!cache || cache.join() !== next.join()) cache = next
  return cache
}

export function writeShortlist(ids) {
  try {
    window.localStorage.setItem(KEY, JSON.stringify([...new Set(ids)].sort((a, b) => a - b)))
  } catch {
    // Private browsing or storage full: the shortlist just won't persist.
  }
  listeners.forEach((l) => l())
}

/** Plots the visitor has saved, kept in this browser only. */
export function useShortlist() {
  const ids = useSyncExternalStore((l) => {
    listeners.add(l)
    return () => listeners.delete(l)
  }, snapshot, () => [])
  const toggle = useCallback((id) => writeShortlist(ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]), [ids])
  return { ids, toggle, has: (id) => ids.includes(id) }
}
