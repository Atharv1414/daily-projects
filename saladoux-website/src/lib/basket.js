import { bowlParts, bowlPrice, bowlProblem } from './bowl.js'
import { find, isOn, sharedAllergens } from './menu.js'

export const MAX_QTY = 10
export const EMPTY_BASKET = { items: [], nextId: 1 }

const ids = (v) => Array.isArray(v) && v.length <= 20 && v.every((id) => typeof id === 'string')
/** True when a line from outside (a request, or saved in the browser) has the shape the rest of the code expects. */
export function isLine(i) {
  if (!Number.isInteger(i?.qty) || i.qty < 1 || i.qty > MAX_QTY) return false
  return i.bowl ? typeof i.bowl.size === 'string' && ids(i.bowl.salads) && ids(i.bowl.toppings) : typeof i.id === 'string'
}

/** Basket reducer. Every action returns a new basket; impossible requests are ignored. */
export function reduce(state, action) {
  switch (action.type) {
    case 'addBowl':
      return { nextId: state.nextId + 1, items: [...state.items, { key: `b${state.nextId}`, bowl: action.bowl, qty: 1 }] }
    case 'addExtra': {
      const key = `x-${action.id}`
      if (!state.items.some((i) => i.key === key)) return { ...state, items: [...state.items, { key, id: action.id, qty: 1 }] }
      return { ...state, items: state.items.map((i) => (i.key === key ? { ...i, qty: Math.min(MAX_QTY, i.qty + 1) } : i)) }
    }
    case 'setQty':
      return {
        ...state,
        items: state.items
          .map((i) => (i.key === action.key ? { ...i, qty: Math.max(0, Math.min(MAX_QTY, action.qty)) } : i))
          .filter((i) => i.qty > 0),
      }
    case 'clear':
      return EMPTY_BASKET
    default:
      return state
  }
}

/**
 * Prices a basket against the menu. The browser uses this to show the order and the server uses it
 * to charge for it, so the two always agree, and a price sent by a browser is never read.
 */
export function priceBasket(menu, items) {
  const lines = items.map((item) => {
    const { key, qty } = item
    if (item.bowl) {
      const { bowl } = item
      const size = find(menu, bowl.size)
      const each = bowlPrice(menu, bowl)
      const name = (id) => find(menu, id)?.name ?? 'No longer on the menu'
      return {
        key, qty, bowl, each, total: each * qty,
        name: `${size?.name ?? 'Salad'} bowl`,
        salads: bowl.salads.map(name),
        toppings: bowl.toppings.map(name),
        allergens: sharedAllergens(bowlParts(menu, bowl)),
        problem: bowlProblem(menu, bowl),
      }
    }
    const extra = find(menu, item.id)
    const known = extra?.kind === 'extra'
    return {
      key, qty, id: item.id, each: known ? extra.price : 0, total: known ? extra.price * qty : 0,
      name: known ? extra.name : 'No longer on the menu',
      salads: [], toppings: [],
      allergens: known ? extra.allergens : null,
      problem: !known ? 'This is no longer on the menu.' : !isOn(extra) ? `${extra.name} has sold out.` : null,
    }
  })
  const allergens = lines.map((l) => l.allergens)
  return {
    lines,
    total: lines.reduce((s, l) => s + l.total, 0),
    count: lines.reduce((s, l) => s + l.qty, 0),
    bowls: lines.reduce((s, l) => s + (l.bowl ? l.qty : 0), 0),
    allergens: allergens.includes(null) ? null : [...new Set(allergens.flat())].sort(),
    problem: lines.find((l) => l.problem)?.problem ?? null,
  }
}

/** How much of a collection time an order uses: its bowls, or one if it is only drinks and bread. */
export const orderLoad = (priced) => Math.max(1, priced.bowls)
