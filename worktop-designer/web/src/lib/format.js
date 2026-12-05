const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })
const whole = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', maximumFractionDigits: 0 })
const dayMonth = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const longDate = new Intl.DateTimeFormat('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' })

export const pounds = (pence) => gbp.format(pence / 100)
export const poundsWhole = (pence) => whole.format(Math.round(pence / 100))
export const mm = (n) => `${n.toLocaleString('en-GB')} mm`
export const hours = (tenths) => `${(tenths / 10).toLocaleString('en-GB', { maximumFractionDigits: 1 })} h`
export const percent = (permille) => `${(permille / 10).toLocaleString('en-GB', { maximumFractionDigits: 1 })}%`
export const weekLabel = (iso) => dayMonth.format(new Date(`${iso}T00:00:00Z`))
export const longDay = (iso) => longDate.format(new Date(`${iso}T00:00:00Z`))
