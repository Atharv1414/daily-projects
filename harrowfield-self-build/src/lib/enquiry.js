// Validation for the enquiry form, kept free of React so it can be tested directly.
export const BUDGETS = ['Under £350,000', '£350,000–£450,000', '£450,000–£550,000', 'Over £550,000']
export const FINANCE = ['Cash', 'Self-build mortgage', 'Selling a home first', 'Not sure yet']

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
const UK_PHONE = /^(?:\+44\s?|0)(?:\d\s?){9,10}$/

export function validateEnquiry(form) {
  const errors = {}
  if (!form.name?.trim()) errors.name = 'Enter your name'
  if (!form.email?.trim()) errors.email = 'Enter your email address'
  else if (!EMAIL.test(form.email.trim())) errors.email = 'Enter an email address like name@example.com'
  if (form.phone?.trim() && !UK_PHONE.test(form.phone.trim())) errors.phone = 'Enter a UK phone number, like 01632 960123, or leave it blank'
  if (!form.plots?.length) errors.plots = 'Choose at least one plot'
  if (!BUDGETS.includes(form.budget)) errors.budget = 'Choose a budget'
  if (!FINANCE.includes(form.finance)) errors.finance = 'Tell us how you plan to pay'
  if ((form.message ?? '').length > 1000) errors.message = `Message must be 1,000 characters or fewer (${form.message.length} now)`
  return errors
}

/** A short, stable reference so a visitor can quote their enquiry. */
export function reference(form) {
  let h = 2166136261
  for (const c of `${form.email}|${[...form.plots].sort().join(',')}`) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0
  return `HL-${h.toString(36).toUpperCase().padStart(7, '0').slice(0, 7)}`
}
