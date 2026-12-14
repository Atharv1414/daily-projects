// Ticket prices (£) and the basket rules for a public evening.

export const PRICES = { adult: 9, concession: 7, child: 5, family: 24 }

export const TICKET_LABELS = {
  adult: 'Adult',
  concession: 'Concession (over 65, student, carer free with a disabled visitor)',
  child: 'Child (5 to 15)',
}

/**
 * Cheapest way to pay for a party. A family ticket covers up to 2 adults and 2 children; we try every number of
 * family tickets and keep the cheapest, so a party of 2 adults + 1 child is told the family ticket is not worth it.
 */
export function bestPrice({ adult = 0, concession = 0, child = 0 }) {
  let best = null
  const maxFamilies = Math.max(Math.ceil(adult / 2), Math.ceil(child / 2))
  for (let f = 0; f <= maxFamilies; f += 1) {
    const adultsLeft = Math.max(0, adult - 2 * f)
    const childrenLeft = Math.max(0, child - 2 * f)
    const total = f * PRICES.family + adultsLeft * PRICES.adult + childrenLeft * PRICES.child + concession * PRICES.concession
    if (!best || total < best.total || (total === best.total && f < best.families)) {
      best = { total, families: f, lines: lines(f, adultsLeft, concession, childrenLeft) }
    }
  }
  const full = adult * PRICES.adult + concession * PRICES.concession + child * PRICES.child
  return { ...best, saving: full - best.total }
}

function lines(families, adult, concession, child) {
  return [
    ['Family ticket', families, PRICES.family],
    ['Adult', adult, PRICES.adult],
    ['Concession', concession, PRICES.concession],
    ['Child', child, PRICES.child],
  ].filter(([, n]) => n > 0).map(([label, n, price]) => ({ label, n, price, subtotal: n * price }))
}

export const people = (t) => (t.adult || 0) + (t.concession || 0) + (t.child || 0)

/** Party rules. Returns a list of { field, message } (empty when the party is fine). */
export function checkParty(t, spaces) {
  const errors = []
  const n = people(t)
  if (n === 0) errors.push({ field: 'adult', message: 'Choose at least one ticket' })
  if ((t.child || 0) > 0 && (t.adult || 0) + (t.concession || 0) === 0) errors.push({ field: 'child', message: 'Children must come with an adult' })
  if ((t.child || 0) > 4 * ((t.adult || 0) + (t.concession || 0)) && (t.adult || 0) + (t.concession || 0) > 0) errors.push({ field: 'child', message: 'One adult can bring up to four children' })
  if (n > 8) errors.push({ field: 'adult', message: 'Groups of more than 8 should book a group visit' })
  if (n > spaces) errors.push({ field: 'adult', message: spaces === 0 ? 'This evening is full' : `Only ${spaces} ${spaces === 1 ? 'space is' : 'spaces are'} left` })
  return errors
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
const UK_PHONE = /^(?:\+44\s?|0)(?:\d\s?){9,10}$/

export function checkDetails(d) {
  const errors = []
  if (!d.name?.trim()) errors.push({ field: 'name', message: 'Enter the lead booker’s name' })
  if (!d.email?.trim()) errors.push({ field: 'email', message: 'Enter an email address for the e-ticket' })
  else if (!EMAIL.test(d.email.trim())) errors.push({ field: 'email', message: 'Enter an email address in the format name@example.com' })
  if (d.phone?.trim() && !UK_PHONE.test(d.phone.trim())) errors.push({ field: 'phone', message: 'Enter a UK phone number, like 07700 900123' })
  if (!d.agree) errors.push({ field: 'agree', message: 'Confirm you have read the visiting advice' })
  return errors
}

export const gbp = (n) => new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', minimumFractionDigits: Number.isInteger(n) ? 0 : 2 }).format(n)

/** Short, unambiguous booking reference (no 0/O, 1/I). */
export function bookingRef(seed) {
  const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  let h = 0
  for (const ch of seed) h = (Math.imul(h, 31) + ch.charCodeAt(0)) >>> 0
  let out = ''
  for (let i = 0; i < 6; i += 1) {
    out += alphabet[h % alphabet.length]
    h = Math.floor(h / alphabet.length) + Math.imul(i + 7, 2654435761) >>> 0
  }
  return `FMO-${out}`
}
