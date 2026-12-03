/** Client-side checks for the weigh-in form. The API validates again; these give fast,
 * specific messages next to the field that needs fixing. */
export function emptyRow() {
  return { sku: '', quantity: '1', bestBefore: '' }
}

export function validateDonation({ source, donor, rows }, today) {
  const errors = {}
  if (!source) errors.source = 'Choose where the donation came from.'
  if (!donor || donor.trim().length < 2) errors.donor = 'Add the donor or collection point (at least 2 letters).'
  const rowErrors = rows.map((row) => {
    const e = {}
    if (!row.sku) e.sku = 'Choose an item.'
    const q = Number(row.quantity)
    if (!Number.isInteger(q) || q < 1 || q > 500) e.quantity = 'Enter a whole number from 1 to 500.'
    if (!/^\d{4}-\d{2}-\d{2}$/.test(row.bestBefore)) e.bestBefore = 'Enter the best-before date.'
    else if (row.bestBefore < '2000-01-01') e.bestBefore = 'That date looks wrong.'
    return e
  })
  if (rowErrors.some((e) => Object.keys(e).length)) errors.rows = rowErrors
  if (rows.length === 0) errors.form = 'Add at least one item.'
  const pastDated = rows.filter((r) => r.bestBefore && r.bestBefore < today).length
  return { errors, valid: Object.keys(errors).length === 0, pastDated }
}

export function toPayload({ source, donor, rows }) {
  return {
    source,
    donor: donor.trim(),
    lines: rows.map((r) => ({ sku: r.sku, quantity: Number(r.quantity), best_before: r.bestBefore })),
  }
}

export function newIdempotencyKey() {
  const random = globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`
  return `web-${random}`.replace(/[^A-Za-z0-9_-]/g, '')
}
