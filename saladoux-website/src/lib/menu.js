/**
 * The menu is a list of items: { id, kind, name, price, diet, allergens, status, salads }.
 *   kind    size | salad | topping (goes in a bowl) | extra (sold on its own)
 *   status  on (being served) | sold-out (shown, cannot be chosen) | off (hidden)
 */
export const find = (menu, id) => menu.find((i) => i.id === id) ?? null
export const ofKind = (menu, kind) => menu.filter((i) => i.kind === kind && i.status !== 'off')
export const isOn = (item) => item?.status === 'on'

/** True when an item carries the café's label for a diet, or when no diet is asked for. */
export const suits = (item, diet) => !diet || item.diet.includes(diet)

/** Diet labels that every one of these items carries. */
export function sharedDiets(items) {
  return items.length ? ['vegan', 'gluten-free'].filter((d) => items.every((i) => suits(i, d))) : []
}

/**
 * Every allergen across these items, or null if any item's allergens are unknown. A partial list
 * would read as "contains only these", which is worse than saying we do not know.
 */
export function sharedAllergens(items) {
  if (items.some((i) => i.allergens === null)) return null
  return [...new Set(items.flatMap((i) => i.allergens))].sort()
}
