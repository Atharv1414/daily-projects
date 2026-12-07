// Who can join (the "common bond") and validation for the membership application.

/** Postcode districts in the union's area. BK and EL are fictional postcode areas. */
export const ELIGIBLE_DISTRICTS = ['BK1', 'BK2', 'BK3', 'BK4', 'BK5', 'BK6', 'BK7', 'BK8', 'BK9', 'EL1', 'EL2', 'EL3', 'EL4']

const POSTCODE = /^([A-Z]{1,2}\d[A-Z\d]?) ?(\d[A-Z]{2})$/

/** "bk3 2lt" → "BK3 2LT"; null if it is not shaped like a UK postcode. */
export function normalisePostcode(text) {
  const compact = String(text ?? '').toUpperCase().replace(/\s+/g, '')
  const m = POSTCODE.exec(compact)
  return m ? `${m[1]} ${m[2]}` : null
}

export function district(postcode) {
  const normal = normalisePostcode(postcode)
  return normal ? normal.split(' ')[0] : null
}

/** Checks the common bond: live or work in the area. Studying counts as working here. */
export function checkBond({ postcode, relation }) {
  const normal = normalisePostcode(postcode)
  if (!normal) return { ok: false, reason: 'format', message: 'That does not look like a UK postcode. Try something like BK3 2LT.' }
  const inArea = ELIGIBLE_DISTRICTS.includes(district(normal))
  if (!inArea) {
    return {
      ok: false,
      reason: 'outside',
      message: `${normal} is outside Brackenmoor and Ellerdale. If you work or study here, use that postcode instead.`,
    }
  }
  return { ok: true, postcode: normal, message: `Good news: ${relation === 'work' ? 'working' : 'living'} in ${normal} means you can join.` }
}

export function ageOn(dobIso, todayIso) {
  const [y, m, d] = dobIso.split('-').map(Number)
  const [ty, tm, td] = todayIso.split('-').map(Number)
  let age = ty - y
  if (tm < m || (tm === m && td < d)) age -= 1
  return age
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const UK_PHONE = /^(?:0|\+44 ?)(?:\d ?){9,10}$/

/** Field-by-field validation for one step of the application. Returns { field: message } for every problem. */
export function validateStep(step, values, todayIso) {
  const e = {}
  if (step === 'about') {
    if (!values.firstName?.trim()) e.firstName = 'Enter your first name.'
    if (!values.lastName?.trim()) e.lastName = 'Enter your last name.'
    if (!/^\d{4}-\d{2}-\d{2}$/.test(values.dob ?? '')) e.dob = 'Enter your date of birth.'
    else {
      const age = ageOn(values.dob, todayIso)
      if (age < 0 || age > 120) e.dob = 'Check your date of birth.'
      else if (age < 16) e.dob = 'You need to be 16 or over to apply online. Ask us about junior savers.'
    }
    if (!EMAIL.test(values.email?.trim() ?? '')) e.email = 'Enter an email address like name@example.com.'
    if (values.phone?.trim() && !UK_PHONE.test(values.phone.trim())) e.phone = 'Enter a UK phone number, like 01632 960 123, or leave it blank.'
  }
  if (step === 'bond') {
    if (!values.relation) e.relation = 'Tell us whether you live or work here.'
    const bond = checkBond({ postcode: values.postcode, relation: values.relation })
    if (!bond.ok) e.postcode = bond.message
    if (values.relation === 'work' && !values.employer?.trim()) e.employer = 'Enter where you work or study.'
  }
  if (step === 'savings') {
    const amount = Number(values.deposit)
    if (!Number.isFinite(amount) || values.deposit === '' || amount < 1) e.deposit = 'Your first deposit must be at least £1.'
    else if (amount > 1000) e.deposit = 'Online, the first deposit is up to £1,000. You can add more once you are a member.'
    else if (!/^\d+(\.\d{1,2})?$/.test(String(values.deposit))) e.deposit = 'Enter pounds and pence, like 10 or 12.50.'
    if (!values.frequency) e.frequency = 'Choose how often you want to save.'
  }
  if (step === 'review') {
    if (!values.terms) e.terms = 'Tick to confirm you have read the member rules.'
  }
  return e
}

export const STEPS = [
  { id: 'about', title: 'About you' },
  { id: 'bond', title: 'Where you live or work' },
  { id: 'savings', title: 'Your savings' },
  { id: 'review', title: 'Check and send' },
]

/** A friendly reference made locally. Nothing is sent anywhere. */
export function referenceFor(values, now = Date.now()) {
  const seed = `${values.lastName ?? ''}${values.postcode ?? ''}${now}`
  let h = 0
  for (const ch of seed) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return `BCU-${(h % 900000) + 100000}`
}
