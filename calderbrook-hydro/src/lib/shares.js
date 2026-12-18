/**
 * The 2027 share offer: withdrawable community shares in a community benefit society. Illustrative only.
 * Interest is a target, not a promise; capital is at risk and not covered by the FSCS.
 */
export const OFFER = {
  min: 100,
  max: 20_000,
  targetRate: 0.04,
  firstInterestYear: 2, // the first year's surplus goes to reserves
  repayFrom: 6, // capital is returned in equal parts from year 6 ...
  repayTo: 20, // ... to year 20
  raising: 180_000,
  raised: 131_450,
  closes: '2027-02-28',
}

export function parseAmount(raw) {
  const text = String(raw ?? '').replace(/[£,\s]/g, '')
  if (!/^\d+$/.test(text)) return null
  return Number(text)
}

export function amountError(raw, offer = OFFER) {
  const n = parseAmount(raw)
  if (n === null) return 'Enter a whole number of pounds, for example 500.'
  if (n < offer.min) return `The smallest holding is £${offer.min}.`
  if (n > offer.max) return `The largest holding is £${offer.max.toLocaleString('en-GB')}, so no one member can dominate.`
  return null
}

/** Year-by-year projection at the target rate on the capital still held. */
export function projection(amount, rate = OFFER.targetRate, offer = OFFER) {
  const repayYears = offer.repayTo - offer.repayFrom + 1
  const slice = amount / repayYears
  let balance = amount
  const rows = []
  for (let year = 1; year <= offer.repayTo; year += 1) {
    const opening = balance
    const interest = year >= offer.firstInterestYear ? opening * rate : 0
    const capital = year >= offer.repayFrom ? Math.min(slice, balance) : 0
    balance = Math.max(0, balance - capital)
    rows.push({ year, opening, interest, capital, closing: balance })
  }
  const interest = rows.reduce((s, r) => s + r.interest, 0)
  const capital = rows.reduce((s, r) => s + r.capital, 0)
  return { rows, interest, capital, total: interest + capital }
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
const POSTCODE = /^[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}$/i

/** Validates the register-interest form; returns { field: message } for every problem. */
export function validateInterest(form, offer = OFFER) {
  const errors = {}
  if (!form.name?.trim()) errors.name = 'Tell us your name.'
  if (!EMAIL.test(form.email?.trim() ?? '')) errors.email = 'Enter an email address like name@example.co.uk.'
  if (!POSTCODE.test(form.postcode?.trim() ?? '')) errors.postcode = 'Enter a UK postcode, for example HX7 8AD.'
  const amount = amountError(form.amount, offer)
  if (amount) errors.amount = amount
  if (!form.adult) errors.adult = 'Members must be 16 or over.'
  if (!form.risk) errors.risk = 'Please confirm you have read the risks.'
  return errors
}

export function gbp(n, decimals = 0) {
  return new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(n)
}
