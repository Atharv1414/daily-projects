/** Packets chosen but not yet borrowed, kept in this browser and shared between its tabs. */
import { useSyncExternalStore } from 'react'

const KEY = 'haverseed.basket'
const listeners = new Set()
let cache = { text: null, items: [] }

function read() {
  let text
  try {
    text = window.localStorage.getItem(KEY)
  } catch {
    // Storage can be blocked. The basket then lasts as long as the page.
    return cache.items
  }
  if (text !== cache.text) {
    let items
    try {
      const parsed = JSON.parse(text ?? '[]')
      items = Array.isArray(parsed) ? parsed.filter((x) => typeof x === 'string') : []
    } catch {
      items = []
    }
    cache = { text, items }
  }
  return cache.items
}

function write(items) {
  const text = JSON.stringify(items)
  cache = { text, items }
  try {
    window.localStorage.setItem(KEY, text)
  } catch {
    // see read()
  }
  listeners.forEach((tell) => tell())
}

export const addToBasket = (slug) => write([...read().filter((s) => s !== slug), slug])
export const removeFromBasket = (slug) => write(read().filter((s) => s !== slug))
export const emptyBasket = () => write([])

function subscribe(tell) {
  listeners.add(tell)
  window.addEventListener('storage', tell)
  return () => {
    listeners.delete(tell)
    window.removeEventListener('storage', tell)
  }
}

export const useBasket = () => useSyncExternalStore(subscribe, read)
