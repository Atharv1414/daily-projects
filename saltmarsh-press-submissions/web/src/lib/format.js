export function longDate(iso) {
  if (!iso) return ''
  return new Date(`${iso.slice(0, 10)}T12:00:00Z`).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  })
}

export function shortDate(iso) {
  if (!iso) return ''
  return new Date(`${iso.slice(0, 10)}T12:00:00Z`).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
    timeZone: 'UTC',
  })
}

export function clockTime(iso) {
  return new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' })
}

export function signed(n, digits = 1) {
  const v = Number(n).toFixed(digits)
  return n > 0 ? `+${v}` : n < 0 ? `−${v.slice(1)}` : v
}

export const thousands = (n) => Number(n).toLocaleString('en-GB')

/** "SPRING-0172" and "k7qp m2xw" typed any way become the canonical form. */
export function normaliseRef(text) {
  const t = text.toUpperCase().replace(/[^A-Z0-9]/g, '')
  const m = t.match(/^([A-Z]+\d{0,4}?)(\d{4})$/)
  return m ? `${m[1]}-${m[2]}` : text.trim().toUpperCase()
}

export function normaliseToken(text) {
  const t = text.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 8)
  return t.length > 4 ? `${t.slice(0, 4)}-${t.slice(4)}` : t
}
