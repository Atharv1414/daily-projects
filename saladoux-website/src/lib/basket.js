import { bowlPrice, describeBowl, proteinById, sideById, sizeById } from './bowl.js'
import { CAFE, DRINKS } from './cafe.js'
import { money } from './money.js'
import { planById, planPrice } from './plans.js'

export const drinkById = (id) => DRINKS.find((d) => d.id === id) ?? null
/** Things sold on their own: drinks, and sides such as the sourdough pitta. */
export const extraById = (id) => drinkById(id) ?? sideById(id) ?? proteinById(id)

export const EMPTY = { items: [], nextId: 1 }

/** Basket reducer. Every action returns a new basket; impossible requests are ignored. */
export function reduce(state, action) {
  switch (action.type) {
    case 'addBowl': {
      const key = `b${state.nextId}`
      return { ...state, nextId: state.nextId + 1, items: [...state.items, { key, kind: 'bowl', bowl: action.bowl, qty: 1 }] }
    }
    case 'addExtra': {
      if (!extraById(action.id)) return state
      const key = `x:${action.id}`
      const existing = state.items.find((i) => i.key === key)
      const items = existing
        ? state.items.map((i) => (i === existing ? { ...i, qty: Math.min(20, i.qty + 1) } : i))
        : [...state.items, { key, kind: 'extra', id: action.id, qty: 1 }]
      return { ...state, items }
    }
    case 'setPlan': {
      // one plan per order: a new plan replaces the old one
      const rest = state.items.filter((i) => i.kind !== 'plan')
      return { ...state, items: [...rest, { key: 'plan', kind: 'plan', plan: action.plan, weeks: action.weeks, days: action.days, dates: action.dates, qty: 1 }] }
    }
    case 'setQty':
      return {
        ...state,
        items: state.items
          .map((i) => (i.key === action.key && i.kind !== 'plan' ? { ...i, qty: Math.max(0, Math.min(20, action.qty)) } : i))
          .filter((i) => i.qty > 0),
      }
    case 'remove':
      return { ...state, items: state.items.filter((i) => i.key !== action.key) }
    case 'clear':
      return EMPTY
    default:
      return state
  }
}

export function unitPrice(item) {
  if (item.kind === 'bowl') return bowlPrice(item.bowl)
  if (item.kind === 'extra') return extraById(item.id).price
  return planPrice(item.plan, item.weeks).total
}

export function describe(item) {
  if (item.kind === 'bowl') return { name: `${sizeById(item.bowl.size).name} bowl`, detail: describeBowl(item.bowl) }
  if (item.kind === 'extra') return { name: extraById(item.id).name, detail: '' }
  return { name: `Lunch plan: ${planById(item.plan).name.toLowerCase()}`, detail: `${item.weeks} weeks, starting ${item.dates[0]}` }
}

export function totals(state) {
  const lines = state.items.map((i) => ({ ...i, ...describe(i), each: unitPrice(i), total: unitPrice(i) * i.qty }))
  return {
    lines,
    total: lines.reduce((s, l) => s + l.total, 0),
    count: lines.reduce((s, l) => s + l.qty, 0),
    needsSlot: lines.some((l) => l.kind !== 'plan'),
    hasPlan: lines.some((l) => l.kind === 'plan'),
  }
}

/** Checks the pre-order form. Returns { field: message } for each problem. */
export function validateCheckout(form, state, days) {
  const errors = {}
  if (!form.name?.trim()) errors.name = 'Enter your name, so the café knows whose order it is.'
  const phone = (form.phone ?? '').replace(/[\s()-]/g, '')
  if (!/^(\+44|0)\d{9,10}$/.test(phone)) errors.phone = 'Enter a UK phone number, in case the café needs to reach you.'
  if (totals(state).needsSlot) {
    const day = days.find((d) => d.date === form.day)
    if (days.length === 0) errors.day = 'There are no collection times in the next week. Message Saladoux on WhatsApp instead.'
    else if (!day) errors.day = 'Choose a collection day.'
    else if (!day.slots.includes(form.slot)) errors.slot = 'Choose a collection time.'
  }
  if ((form.notes ?? '').length > 300) errors.notes = 'Keep notes under 300 characters.'
  return errors
}

/** "Tuesday 22 December" for an Exeter date string. */
export function longDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
}

/**
 * The pre-order as a WhatsApp message, ready for the customer to paste and send to Saladoux.
 * Saladoux takes pre-orders on WhatsApp, so the website prepares the message; it never sends it.
 */
export function preorderMessage(form, state) {
  const t = totals(state)
  const lines = [`Hello ${CAFE.name}! I'd like to pre-order, please.`, '']
  for (const l of t.lines) {
    if (l.kind === 'plan') lines.push(`• ${l.name}, ${l.weeks} weeks from ${longDate(l.dates[0])} (${money(l.total)})`)
    else lines.push(`• ${l.qty} × ${l.name}${l.detail ? `: ${l.detail}` : ''} (${money(l.total)})`)
  }
  lines.push('', `Total: ${money(t.total)}`)
  if (t.needsSlot && form.day && form.slot) lines.push(`Collection: ${longDate(form.day)} at ${form.slot}`)
  lines.push(`Name: ${form.name.trim()}`, `Phone: ${form.phone.trim()}`)
  if (form.notes?.trim()) lines.push(`Notes: ${form.notes.trim()}`)
  return lines.join('\n')
}
