import { useSyncExternalStore } from 'react'
import { BALL, shade } from './yarn.js'

const KEY = 'skerravoe-basket'
export const MAX_BALLS = 40
export const PATTERN_PENCE = 650
export const FREE_DELIVERY = 6000
const listeners = new Set()
let cached = { raw: undefined, items: [] }

/** A basket line is either loose balls { shade, balls } or a kit { kit, name, balls: [[shade, n]] }. */
const valid = (i) =>
  (shade(i?.shade) && Number.isInteger(i.balls) && i.balls > 0 && i.balls <= MAX_BALLS)
  || (typeof i?.kit === 'string' && typeof i.name === 'string' && Array.isArray(i.balls)
    && i.balls.every(([id, n]) => shade(id) && Number.isInteger(n) && n > 0))

export function read() {
  let raw
  try {
    raw = localStorage.getItem(KEY)
  } catch {
    return cached.items // Storage is blocked: the basket lasts as long as the page.
  }
  if (raw !== cached.raw) {
    let items
    try {
      items = JSON.parse(raw ?? '[]').filter(valid)
    } catch {
      items = []
    }
    cached = { raw, items }
  }
  return cached.items
}

function write(items) {
  const raw = JSON.stringify(items)
  cached = { raw, items }
  try {
    localStorage.setItem(KEY, raw)
  } catch {
    // Carry on with the copy in memory.
  }
  listeners.forEach((l) => l())
}

export function addBalls(id, count = 1) {
  const items = read()
  const held = items.find((i) => i.shade === id)
  const balls = Math.min(MAX_BALLS, (held?.balls ?? 0) + count)
  write(held ? items.map((i) => (i === held ? { ...i, balls } : i)) : [...items, { shade: id, balls }])
}

export function setBalls(id, count) {
  const balls = Math.min(MAX_BALLS, Math.max(0, Math.trunc(count) || 0))
  write(read().flatMap((i) => (i.shade !== id ? [i] : balls ? [{ ...i, balls }] : [])))
}

/** Adding the same design twice replaces it: one pattern makes one jumper. */
export const addKit = (kit, name, yarn) =>
  write([...read().filter((i) => i.kit !== kit), { kit, name, balls: yarn.map((y) => [y.id, y.balls]) }])

export const removeKit = (kit) => write(read().filter((i) => i.kit !== kit))

export const empty = () => write([])

const ballsIn = (item) => (item.kit ? item.balls.reduce((n, [, b]) => n + b, 0) : item.balls)

export const linePence = (item) => ballsIn(item) * BALL.pence + (item.kit ? PATTERN_PENCE : 0)

export const countItems = (items) => items.reduce((n, i) => n + (i.kit ? 1 : i.balls), 0)

export function totals(items, delivery = 'post') {
  const goods = items.reduce((n, i) => n + linePence(i), 0)
  const post = goods === 0 || delivery === 'collect' || goods >= FREE_DELIVERY ? 0 : 395
  return { goods, post, total: goods + post }
}

function subscribe(listener) {
  listeners.add(listener)
  window.addEventListener('storage', listener)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', listener)
  }
}

export const useBasket = () => useSyncExternalStore(subscribe, read, () => [])
