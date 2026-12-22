import { find, isOn, ofKind } from './menu.js'

/** A bowl is a size, that many salads, and any number of toppings, all by id. */
export const EMPTY_BOWL = { size: 'medium', salads: [], toppings: [] }

export const slotsIn = (menu, bowl) => find(menu, bowl.size)?.salads ?? 0
export const isFull = (menu, bowl) => bowl.salads.length >= slotsIn(menu, bowl)

/** Adds or removes a salad, never going past the size's limit. */
export function toggleSalad(menu, bowl, id) {
  if (bowl.salads.includes(id)) return { ...bowl, salads: bowl.salads.filter((s) => s !== id) }
  if (isFull(menu, bowl) || !isOn(find(menu, id))) return bowl
  return { ...bowl, salads: [...bowl.salads, id] }
}

/** Changing size keeps the first salads that still fit. */
export function setSize(menu, bowl, size) {
  return { ...bowl, size, salads: bowl.salads.slice(0, find(menu, size).salads) }
}

/** The next size up, or null at the largest. */
export function nextSize(menu, bowl) {
  const now = slotsIn(menu, bowl)
  return ofKind(menu, 'size').filter((s) => isOn(s) && s.salads > now).sort((a, b) => a.salads - b.salads)[0] ?? null
}

export function toggleTopping(bowl, id) {
  const { toppings } = bowl
  return { ...bowl, toppings: toppings.includes(id) ? toppings.filter((t) => t !== id) : [...toppings, id] }
}

/** Everything in the bowl as menu items, skipping any that have left the menu. */
export const bowlParts = (menu, bowl) => [...bowl.salads, ...bowl.toppings].map((id) => find(menu, id)).filter(Boolean)

export function bowlPrice(menu, bowl) {
  return (find(menu, bowl.size)?.price ?? 0) + bowl.toppings.reduce((sum, id) => sum + (find(menu, id)?.price ?? 0), 0)
}

/** The first reason this bowl cannot be ordered, as a sentence, or null when it can. */
export function bowlProblem(menu, bowl) {
  const size = find(menu, bowl.size)
  if (size?.kind !== 'size' || !isOn(size)) return 'Choose a bowl size.'
  const wrongKind = bowl.salads.some((id) => find(menu, id)?.kind !== 'salad') || bowl.toppings.some((id) => find(menu, id)?.kind !== 'topping')
  if (wrongKind) return 'Something in this bowl is no longer on the menu.'
  const gone = [...bowl.salads, ...bowl.toppings].map((id) => find(menu, id)).find((i) => !isOn(i))
  if (gone) return `${gone.name} has sold out. Swap it for something else.`
  if (new Set(bowl.salads).size !== bowl.salads.length || new Set(bowl.toppings).size !== bowl.toppings.length) return 'Each salad can go in a bowl once.'
  const missing = size.salads - bowl.salads.length
  if (missing > 0) return `Pick ${missing} more ${missing === 1 ? 'salad' : 'salads'} to fill your ${size.name.toLowerCase()} bowl.`
  if (missing < 0) return `A ${size.name.toLowerCase()} bowl holds ${size.salads} salads.`
  return null
}
