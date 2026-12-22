/**
 * Who an order is for, remembered in this tab while someone is away on the payment page. Forgotten
 * once they have paid, in case the computer is shared.
 */
const KEY = 'saladoux-details'

export function savedContact() {
  try {
    const { name = '', email = '', phone = '', notes = '' } = JSON.parse(window.sessionStorage.getItem(KEY)) ?? {}
    return { name, email, phone, notes }
  } catch {
    return {}
  }
}

export function saveContact({ name, email, phone, notes }) {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify({ name, email, phone, notes }))
  } catch {
    // Only a convenience, so it can be missing.
  }
}

export function forgetContact() {
  try {
    window.sessionStorage.removeItem(KEY)
  } catch {
    // Nothing was saved.
  }
}
