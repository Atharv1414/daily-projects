/** The life of an order. Only these moves are allowed; anything else is refused. */
const MOVES = {
  pending: ['paid', 'expired'],
  expired: ['paid'], // a payment that lands late is still honoured
  paid: ['preparing', 'cancelled'],
  preparing: ['ready', 'cancelled'],
  ready: ['collected', 'cancelled'],
  collected: [],
  cancelled: [],
}
export const STATUSES = Object.keys(MOVES)
export const canMove = (from, to) => MOVES[from]?.includes(to) ?? false
/** Orders the kitchen still has to do something about. */
export const ACTIVE = ['paid', 'preparing', 'ready']

export const NOTES_MAX = 300
export const NAME_MAX = 60

const cleanPhone = (phone) => String(phone ?? '').replace(/[\s()-]/g, '')

/** Checks the checkout form. Returns { field: message } for each problem. */
export function checkoutProblems(form, days, load = 1) {
  const errors = {}
  const day = days.find((d) => d.date === form.date)
  const time = day?.times.find((t) => t.time === form.time)
  if (!day) errors.date = 'Choose a collection day.'
  else if (!form.time) errors.time = 'Choose a collection time.'
  else if (!time) errors.time = 'That time has passed. Choose a later one.'
  else if (time.left < load) errors.time = time.left > 0 ? `Only ${time.left} more ${time.left === 1 ? 'bowl fits' : 'bowls fit'} at that time. Choose another.` : 'That time is now full. Choose another.'
  const name = String(form.name ?? '').trim()
  if (!name) errors.name = 'Enter your name, so we can call it out.'
  else if (name.length > NAME_MAX) errors.name = `Keep your name under ${NAME_MAX} characters.`
  if (!/^(\+44|0)\d{9,10}$/.test(cleanPhone(form.phone))) errors.phone = 'Enter a UK phone number, like 07700 900456.'
  if (String(form.notes ?? '').length > NOTES_MAX) errors.notes = `Keep this under ${NOTES_MAX} characters.`
  return errors
}
