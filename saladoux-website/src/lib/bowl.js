import { PROTEINS, SALADS, SIDES, SIZES } from './cafe.js'

const byId = (list, id) => list.find((x) => x.id === id) ?? null
export const sizeById = (id) => byId(SIZES, id)
export const saladById = (id) => byId(SALADS, id)
export const proteinById = (id) => byId(PROTEINS, id)
export const sideById = (id) => byId(SIDES, id)

/** True when an item carries the diet label (or no diet is asked for). */
export function suits(item, diet) {
  if (!diet) return true
  return (item.diet ?? []).includes(diet)
}

export const EMPTY_BOWL = { size: 'medium', salads: [], proteins: [], sides: [] }

/** Adds or removes a salad, never going past the size's limit. */
export function toggleSalad(bowl, id) {
  if (bowl.salads.includes(id)) return { ...bowl, salads: bowl.salads.filter((s) => s !== id) }
  if (bowl.salads.length >= sizeById(bowl.size).salads) return bowl
  return { ...bowl, salads: [...bowl.salads, id] }
}

/** Changing size keeps the first salads that still fit. */
export function setSize(bowl, size) {
  return { ...bowl, size, salads: bowl.salads.slice(0, sizeById(size).salads) }
}

export function toggleIn(bowl, field, id) {
  const list = bowl[field]
  return { ...bowl, [field]: list.includes(id) ? list.filter((x) => x !== id) : [...list, id] }
}

/** Price in pence: the bowl size plus any proteins and sides. */
export function bowlPrice(bowl) {
  return (
    sizeById(bowl.size).price +
    bowl.proteins.reduce((s, p) => s + proteinById(p).price, 0) +
    bowl.sides.reduce((s, p) => s + sideById(p).price, 0)
  )
}

/** Labels the whole bowl carries: only those every part of it carries. */
export function bowlDiets(bowl) {
  const parts = [...bowl.salads.map(saladById), ...bowl.proteins.map(proteinById), ...bowl.sides.map(sideById)]
  if (parts.length === 0) return []
  return ['vegan', 'gluten-free'].filter((d) => parts.every((p) => suits(p, d)))
}

/** Problems that stop the bowl going in the order. */
export function validateBowl(bowl) {
  const size = sizeById(bowl.size)
  if (!size) return ['Choose a bowl size.']
  const missing = size.salads - bowl.salads.length
  return missing > 0 ? [`Pick ${missing} more ${missing === 1 ? 'salad' : 'salads'} for a ${size.name.toLowerCase()} bowl.`] : []
}

/** One line describing a bowl's contents, for the order and the WhatsApp message. */
export function describeBowl(bowl) {
  const salads = bowl.salads.map((s) => saladById(s).name.toLowerCase()).join('; ')
  const extras = [...bowl.proteins.map((p) => proteinById(p).name.toLowerCase()), ...bowl.sides.map((s) => sideById(s).name.toLowerCase())]
  return extras.length ? `${salads}; with ${extras.join(' and ')}` : salads
}
