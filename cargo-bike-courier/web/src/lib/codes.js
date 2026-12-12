/** Tracking codes: a port of normalise_tracking_code in api/src/cargo_bike_courier/security.py. */
const CROCKFORD = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'

export function checkDigit(body) {
  let total = 0
  for (let i = 0; i < body.length; i += 1) total += (i + 1) * CROCKFORD.indexOf(body[i])
  return CROCKFORD[total % 31]
}

export function normaliseCode(raw) {
  let text = String(raw ?? '').trim().toUpperCase().replace(/[\s-]/g, '')
  if (text.startsWith('SS')) text = text.slice(2)
  text = text.replace(/O/g, '0').replace(/[IL]/g, '1')
  if (text.length !== 6 || [...text].some((c) => !CROCKFORD.includes(c))) return null
  const body = text.slice(0, 5)
  return checkDigit(body) === text[5] ? `SS-${body}${text[5]}` : null
}
