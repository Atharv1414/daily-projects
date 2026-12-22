import { isSamplePhone } from './cafe.js'
import { addDays } from './hours.js'
import { isEmail, isPhone } from './order.js'

/** The smallest and largest values that make sense, for the staff screen and the server. */
export const LIMITS = { bowlsPerTime: [1, 60], noticeMinutes: [5, 180], daysAhead: [0, 14] }

const isDate = (s) => typeof s === 'string' && /^\d{4}-\d\d-\d\d$/.test(s) && addDays(s, 0) === s

/** The first thing wrong with a list of closing dates, or null. */
export function closuresProblem(closures) {
  if (!Array.isArray(closures) || closures.length > 60) return 'That list of closing dates could not be read.'
  for (const c of closures) {
    if (!isDate(c?.from) || !isDate(c?.to)) return 'Choose the first and last day you’re closed.'
    if (c.to < c.from) return 'The last day can’t be before the first.'
    if (typeof c.reason !== 'string' || c.reason.trim().length < 2 || c.reason.length > 60) return 'Say why in a few words, like “Summer holiday”. Customers see this.'
  }
  return null
}

/**
 * Checks everything the café can set for itself. Returns { field: message } for each problem.
 * Until the site is live, details can be left for later. After that, none can be taken away.
 */
export function detailsProblems(d, { live = false } = {}) {
  const errors = {}
  if (!isPhone(d.phone)) errors.phone = 'Enter a UK phone number, like 01392 123456.'
  else if (live && isSamplePhone(d.phone)) errors.phone = 'That number is made up. Enter the café’s own.'
  if (d.email ? !isEmail(d.email) : live) errors.email = 'Enter an email address, like hello@example.com.'
  if (d.legalName ? d.legalName.length < 2 || d.legalName.length > 120 : live) errors.legalName = 'Enter the business’s registered name, or the owner’s full name.'
  if (d.companyNumber && !/^[A-Z0-9]{8}$/.test(d.companyNumber)) errors.companyNumber = 'A company number has 8 characters, like 01234567.'
  if (d.companyNumber && d.registeredOffice.length < 10) errors.registeredOffice = 'A company has to show its registered office address.'
  if (d.registeredOffice.length > 200) errors.registeredOffice = 'Keep the address under 200 characters.'
  if (d.vatNumber && !/^(GB)?(\d{9}|\d{12})$/.test(d.vatNumber)) errors.vatNumber = 'A VAT number has 9 or 12 digits.'
  for (const [field, [least, most]] of Object.entries(LIMITS)) {
    if (!Number.isInteger(d[field]) || d[field] < least || d[field] > most) errors[field] = `Enter a whole number from ${least} to ${most}.`
  }
  const closures = closuresProblem(d.closures)
  if (closures) errors.closures = closures
  return errors
}

/** The business details UK websites have to show, as sentences. */
export function businessLines(d) {
  const register = /^SC/.test(d.companyNumber) ? 'Scotland' : /^(NI|R)/.test(d.companyNumber) ? 'Northern Ireland' : 'England and Wales'
  return [
    d.companyNumber ? `Registered in ${register}, company number ${d.companyNumber}. Registered office: ${d.registeredOffice}.` : '',
    d.vatNumber ? `VAT number ${d.vatNumber}.` : '',
  ].filter(Boolean)
}
