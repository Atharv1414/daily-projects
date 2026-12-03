/**
 * A port of the API's parcel_template() so the public "what's in a parcel" calculator works
 * without a voucher. A unit test checks it against templates recorded from the real API.
 */
export const CATEGORY_ORDER = [
  'tinned_protein',
  'tinned_veg',
  'tinned_fruit',
  'pasta_rice',
  'cereal',
  'soup',
  'sauces',
  'tea_coffee',
  'uht_milk',
  'toiletries',
]

export function parcelTemplate(adults, children) {
  if (!Number.isInteger(adults) || !Number.isInteger(children)) throw new RangeError('whole numbers only')
  if (adults < 1 || children < 0 || adults + children > 12) {
    throw new RangeError('A household has 1 to 12 people, including at least one adult.')
  }
  const people = adults + children
  return {
    tinned_protein: Math.max(2, people),
    tinned_veg: 2 + people,
    tinned_fruit: 1 + children,
    pasta_rice: Math.max(1, Math.ceil(people / 2)),
    cereal: 1 + (people >= 4 ? 1 : 0),
    soup: people,
    sauces: 1 + (people >= 3 ? 1 : 0),
    tea_coffee: 1,
    uht_milk: 1 + (people >= 3 ? 1 : 0) + Math.floor(children / 2),
    toiletries: 1 + (people >= 4 ? 1 : 0),
  }
}

export function totalItems(template) {
  return Object.values(template).reduce((a, b) => a + b, 0)
}
