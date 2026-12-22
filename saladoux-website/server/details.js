import { SAMPLE_DETAILS } from '../src/lib/cafe.js'
import { detailsProblems, LIMITS } from '../src/lib/details.js'
import { getSetting, setSetting } from './db.js'
import { Refusal } from './errors.js'

const TEXT = ['phone', 'email', 'legalName', 'companyNumber', 'registeredOffice', 'vatNumber']
const COMPACT = ['companyNumber', 'vatNumber'] // written with spaces as often as without

/** What the café has set for itself, over the samples a new database starts with. */
export const readDetails = (db) => ({ ...SAMPLE_DETAILS, ...JSON.parse(getSetting(db, 'details') ?? '{}') })

/**
 * The details customers see. Until the site is live that is only the made-up phone number, so a
 * public demo never shows the café's own number, or who is behind it.
 */
export function publicDetails(db, live) {
  const { limitsConfirmed: _l, closuresConfirmed: _c, policiesAgreed: _p, ...shown } = readDetails(db)
  if (live) return shown
  const hidden = Object.fromEntries(TEXT.map((key) => [key, SAMPLE_DETAILS[key]]))
  return { ...shown, ...hidden }
}

/** Saves changes from the staff screen. Saving a limit or a closing date is what confirms it. */
export function updateDetails(db, changes, { live, today }) {
  const next = readDetails(db)
  for (const key of TEXT) {
    if (!(key in changes)) continue
    const value = String(changes[key] ?? '').trim().replace(/\s+/g, ' ')
    next[key] = COMPACT.includes(key) ? value.replace(/ /g, '').toUpperCase() : value
  }
  for (const key of Object.keys(LIMITS)) {
    if (!(key in changes)) continue
    next[key] = changes[key]
    next.limitsConfirmed = true
  }
  if ('closures' in changes) {
    next.closures = changes.closures
    next.closuresConfirmed = true
  }
  if (changes.policiesAgreed === true) next.policiesAgreed ||= today

  const problems = detailsProblems(next, { live })
  if (Object.keys(problems).length) throw new Refusal(422, 'That hasn’t been saved. Check the fields marked in red.', problems)
  next.closures = next.closures
    .map(({ from, to, reason }) => ({ from, to, reason: reason.trim() }))
    .filter((c) => c.to >= today)
    .sort((a, b) => (a.from < b.from ? -1 : 1))
  setSetting(db, 'details', JSON.stringify(next))
  return next
}
