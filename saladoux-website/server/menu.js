import { randomUUID } from 'node:crypto'
import { ALLERGENS, DIETS } from '../src/lib/cafe.js'
import { Refusal } from './errors.js'

const fromRow = (r) => ({
  id: r.id,
  kind: r.kind,
  name: r.name,
  price: r.price,
  priceConfirmed: r.price_confirmed === 1,
  ...(r.kind === 'size' ? { salads: r.salads } : null),
  diet: JSON.parse(r.diet),
  allergens: r.allergens === null ? null : JSON.parse(r.allergens),
  status: r.status,
})

export const readMenu = (db) => db.prepare('SELECT * FROM menu_items ORDER BY position').all().map(fromRow)

const listOf = (value, allowed) => Array.isArray(value) && value.every((v) => allowed.includes(v))

function check(item, live) {
  const name = String(item.name ?? '').trim()
  if (name.length < 2 || name.length > 90) throw new Refusal(422, 'Give the dish a name of 2 to 90 characters.')
  if (item.kind === 'salad' ? item.price !== null : !Number.isInteger(item.price) || item.price < 0 || item.price > 10_000) throw new Refusal(422, 'Enter a price between £0 and £100.')
  if (!listOf(item.diet, Object.keys(DIETS))) throw new Refusal(422, 'That diet label is not one Saladoux uses.')
  if (item.allergens !== null && !listOf(item.allergens, ALLERGENS)) throw new Refusal(422, 'That allergen is not one of the 14.')
  if (!['on', 'sold-out', 'off'].includes(item.status)) throw new Refusal(422, 'Choose on, sold out or off.')
  if (live && item.status !== 'off') {
    if (item.kind !== 'size' && item.allergens === null) throw new Refusal(422, `Set the allergens for ${name} before serving it.`)
    if (item.price !== null && !item.priceConfirmed) throw new Refusal(422, `Set the price of ${name} before serving it.`)
  }
  return { ...item, name }
}

/** Sold out means sold out today, so whatever ran out yesterday goes back on. "Off" stays off until someone turns it on. */
export const resetSoldOut = (db, today) => db.prepare("UPDATE menu_items SET status = 'on' WHERE status = 'sold-out' AND sold_out_on < ?").run(today)

/** Changes a dish. Only the fields sent are touched; saving a price marks it as confirmed. */
export function updateItem(db, id, changes, { live, today }) {
  const row = db.prepare('SELECT * FROM menu_items WHERE id = ?').get(id)
  if (!row) throw new Refusal(404, 'That dish is not on the menu.')
  const now = fromRow(row)
  const pick = Object.fromEntries(['name', 'price', 'diet', 'allergens', 'status'].filter((k) => k in changes).map((k) => [k, changes[k]]))
  const next = check({ ...now, ...pick, priceConfirmed: now.priceConfirmed || 'price' in pick }, live)
  db.prepare('UPDATE menu_items SET name = ?, price = ?, price_confirmed = ?, diet = ?, allergens = ?, status = ?, sold_out_on = ? WHERE id = ?').run(
    next.name, next.price, next.priceConfirmed ? 1 : 0, JSON.stringify(next.diet),
    next.allergens === null ? null : JSON.stringify(next.allergens), next.status, 'status' in pick ? today : row.sold_out_on, id,
  )
  return readMenu(db)
}

/** Adds a salad to the counter. The other kinds are fixed: the café has one set of sizes. */
export function addSalad(db, body, { live }) {
  const item = check({ kind: 'salad', price: null, name: body.name, diet: body.diet ?? [], allergens: body.allergens ?? null, status: 'on' }, live)
  const slug = item.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40)
  const id = `${slug || 'salad'}-${randomUUID().slice(0, 4)}`
  const { next } = db.prepare('SELECT MAX(position) + 1 AS next FROM menu_items').get()
  db.prepare('INSERT INTO menu_items (id, kind, name, diet, allergens, status, position) VALUES (?, ?, ?, ?, ?, ?, ?)').run(
    id, 'salad', item.name, JSON.stringify(item.diet), item.allergens === null ? null : JSON.stringify(item.allergens), item.status, next,
  )
  return readMenu(db)
}
