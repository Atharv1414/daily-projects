const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })
const whole = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', minimumFractionDigits: 0, maximumFractionDigits: 0 })

/** Formats pence as pounds: 4800 -> "£48", 2850 -> "£28.50". Whole pounds drop the pence. */
export function money(pence) {
  if (!Number.isFinite(pence)) throw new TypeError('pence must be a finite number')
  return pence % 100 === 0 ? whole.format(pence / 100) : gbp.format(pence / 100)
}
