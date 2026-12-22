import { useSyncExternalStore } from 'react'
import { EMPTY_BASKET, isLine, reduce } from './lib/basket.js'
import { EMPTY_BOWL } from './lib/bowl.js'

/**
 * The customer's order in progress: the basket, the half-built bowl and the order they went off to
 * pay for. Kept in localStorage so it survives a reload or a trip to the payment page. Storage can
 * be missing or full, so every access is guarded and the site works without it.
 */
const KEY = 'saladoux-v2'
const EMPTY = { basket: EMPTY_BASKET, draft: EMPTY_BOWL, paying: null }
const listeners = new Set()
let state = null

function load() {
  try {
    const saved = JSON.parse(window.localStorage.getItem(KEY))
    const items = Array.isArray(saved?.basket?.items) ? saved.basket.items.filter((i) => typeof i?.key === 'string' && isLine(i)) : []
    const draft = isLine({ qty: 1, bowl: saved?.draft }) && saved.draft ? saved.draft : EMPTY_BOWL
    return { basket: { items, nextId: Number(saved?.basket?.nextId) || items.length + 1 }, draft, paying: saved?.paying ?? null }
  } catch {
    return EMPTY
  }
}

const read = () => (state ??= load())
function write(next) {
  state = next
  try {
    window.localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    // Kept in memory only.
  }
  listeners.forEach((l) => l())
}

export const dispatch = (action) => write({ ...read(), basket: reduce(read().basket, action) })
export const setDraft = (draft) => write({ ...read(), draft })
export const setPaying = (token) => write({ ...read(), paying: token })
/** Empties the basket once its order has been paid for. */
export const finishPaying = (token) => read().paying === token && write({ ...read(), basket: EMPTY_BASKET, paying: null })

const subscribe = (l) => {
  listeners.add(l)
  return () => listeners.delete(l)
}
export const useOrder = () => useSyncExternalStore(subscribe, read, () => EMPTY)

/** Forgets the whole order. */
export const reset = () => write(EMPTY)
