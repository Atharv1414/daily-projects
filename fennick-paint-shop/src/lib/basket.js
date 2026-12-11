// The basket: a reducer, totals and safe persistence in localStorage.
import { colourBySlug, finishById, TESTER } from './catalogue.js'
import { deliveryCost } from './checkout.js'

export const MAX_QTY = 20
const KEY = 'fennick-basket-v1'

export const lineKey = (slug, finishId, litres) => `${slug}|${finishId}|${litres}`

/** Looks a product up in the catalogue so prices always come from the price list, never the client. */
export function priceOf(slug, finishId, litres) {
  if (!colourBySlug(slug)) return null
  if (finishId === 'tester') return litres === TESTER.litres ? TESTER.price : null
  const size = finishById(finishId)?.sizes.find((s) => s.litres === litres)
  return size ? size.price : null
}

export function basketReducer(lines, action) {
  switch (action.type) {
    case 'add': {
      const { slug, finishId, litres } = action
      const price = priceOf(slug, finishId, litres)
      if (price === null) return lines
      const qty = Math.max(1, Math.floor(action.qty ?? 1))
      const key = lineKey(slug, finishId, litres)
      const existing = lines.find((l) => l.key === key)
      if (existing) return lines.map((l) => (l.key === key ? { ...l, qty: Math.min(MAX_QTY, l.qty + qty) } : l))
      return [...lines, { key, slug, finishId, litres, price, qty: Math.min(MAX_QTY, qty) }]
    }
    case 'setQty': {
      const qty = Math.floor(Number(action.qty))
      if (!Number.isFinite(qty)) return lines
      if (qty <= 0) return lines.filter((l) => l.key !== action.key)
      return lines.map((l) => (l.key === action.key ? { ...l, qty: Math.min(MAX_QTY, qty) } : l))
    }
    case 'remove':
      return lines.filter((l) => l.key !== action.key)
    case 'clear':
      return []
    default:
      return lines
  }
}

export function totals(lines, delivery, postcode) {
  const subtotal = round2(lines.reduce((sum, l) => sum + l.price * l.qty, 0))
  const shipping = delivery && lines.length ? deliveryCost(delivery, subtotal, postcode) : 0
  const total = round2(subtotal + shipping)
  return { subtotal, shipping, total, vat: round2(total / 6), items: lines.reduce((n, l) => n + l.qty, 0) }
}

/** Reads a saved basket, dropping anything that no longer matches the price list. */
export function loadBasket(storage = globalThis.localStorage) {
  try {
    const saved = JSON.parse(storage?.getItem(KEY) ?? '[]')
    if (!Array.isArray(saved)) return []
    return saved.reduce((lines, l) => basketReducer(lines, { type: 'add', slug: l.slug, finishId: l.finishId, litres: l.litres, qty: l.qty }), [])
  } catch {
    return []
  }
}

export function saveBasket(lines, storage = globalThis.localStorage) {
  try {
    storage?.setItem(KEY, JSON.stringify(lines.map(({ slug, finishId, litres, qty }) => ({ slug, finishId, litres, qty }))))
  } catch {
    // storage full or blocked: the basket still works for this visit
  }
}

const round2 = (v) => Math.round(v * 100) / 100
