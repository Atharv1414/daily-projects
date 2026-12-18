import { useSyncExternalStore } from 'react'
import { EMPTY, reduce } from './basket.js'

/**
 * The basket lives outside React so every page shares it, and in localStorage so it survives
 * a reload. Storage can be missing or full (private windows, embedded previews), so every access
 * is guarded and the site still works without it.
 */
const KEY = 'saladoux-basket-v1'
let state = load()
const listeners = new Set()

function load() {
  try {
    const raw = window.localStorage.getItem(KEY)
    return raw ? { ...EMPTY, ...JSON.parse(raw) } : EMPTY
  } catch {
    return EMPTY
  }
}

export function dispatch(action) {
  const next = reduce(state, action)
  if (next === state) return
  state = next
  try {
    window.localStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    // storage unavailable: keep the basket in memory only
  }
  listeners.forEach((l) => l())
}

const subscribe = (l) => {
  listeners.add(l)
  return () => listeners.delete(l)
}

export function useBasket() {
  return useSyncExternalStore(subscribe, () => state, () => EMPTY)
}

/** For tests. */
export function resetBasket() {
  state = EMPTY
  try {
    window.localStorage.removeItem(KEY)
  } catch {
    // ignore
  }
  listeners.forEach((l) => l())
}

/** The order just placed, kept for the confirmation page (in memory only). */
let lastOrder = null
export const setLastOrder = (o) => {
  lastOrder = o
}
export const getLastOrder = () => lastOrder
