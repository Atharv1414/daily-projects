export const ROLES = {
  presenting: 'Presenting',
  production: 'Producing and research',
  engineering: 'Studio engineering',
  news: 'News reporting',
  outreach: 'Outreach and events',
}

export const EMPTY_APPLICATION = { name: '', email: '', phone: '', postcode: '', dateOfBirth: '', roles: [], availability: [], about: '', consent: false }

const UK_POSTCODE = /^(GIR ?0AA|[A-PR-UWYZ][A-HK-Y]?\d[A-Z\d]? ?\d[ABD-HJLNP-UW-Z]{2})$/i
const UK_PHONE = /^(?:\+44\s?|0)(?:\d\s?){9,10}$/

function ageOn(dateOfBirth, today) {
  const dob = new Date(`${dateOfBirth}T00:00:00Z`)
  const now = new Date(`${today}T00:00:00Z`)
  let age = now.getUTCFullYear() - dob.getUTCFullYear()
  const before = now.getUTCMonth() < dob.getUTCMonth() || (now.getUTCMonth() === dob.getUTCMonth() && now.getUTCDate() < dob.getUTCDate())
  if (before) age -= 1
  return age
}

/** Returns { field: message } for every problem, written to tell the person how to fix it. */
export function validateApplication(form, today) {
  const errors = {}
  if (form.name.trim().length < 2) errors.name = 'Tell us your name so we know what to call you.'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(form.email.trim())) errors.email = 'Enter an email address like name@example.co.uk.'
  if (form.phone.trim() && !UK_PHONE.test(form.phone.trim())) errors.phone = 'Enter a UK phone number, like 01422 555 019, or leave it blank.'
  if (!UK_POSTCODE.test(form.postcode.trim())) errors.postcode = 'Enter a UK postcode, like HX7 8AB.'
  if (!form.dateOfBirth) errors.dateOfBirth = 'Enter your date of birth.'
  else {
    const age = ageOn(form.dateOfBirth, today)
    if (Number.isNaN(age) || age > 110) errors.dateOfBirth = 'Check the date of birth; it does not look right.'
    else if (age < 16) errors.dateOfBirth = 'Volunteers need to be 16 or over. Under-16s can join Kids’ Takeover instead.'
  }
  if (form.roles.length === 0) errors.roles = 'Choose at least one thing you would like to try.'
  if (form.availability.length === 0) errors.availability = 'Choose at least one time you could usually come in.'
  if (form.about.trim().length > 600) errors.about = `Keep this under 600 characters (you have ${form.about.trim().length}).`
  if (!form.consent) errors.consent = 'We need your agreement to keep these details until we reply.'
  return errors
}
