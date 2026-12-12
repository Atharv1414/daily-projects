const GBP = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' })
const INT = new Intl.NumberFormat('en-GB')

export const pounds = (pence) => GBP.format(pence / 100)
export const int = (n) => INT.format(n)
export const km = (m) => `${(m / 1000).toFixed(m < 10000 ? 2 : 1)} km`
export const metres = (m) => `${INT.format(m)} m`

const DAY = new Intl.DateTimeFormat('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
const TIME = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' })

/** API times are naive Kelderby local times ("2026-12-14T08:00"): parse them as local. */
export function localDate(iso) {
  const [d, t = '00:00'] = iso.split('T')
  const [y, m, day] = d.split('-').map(Number)
  const [hh, mm] = t.split(':').map(Number)
  return new Date(y, m - 1, day, hh, mm)
}

export const dayLabel = (iso) => DAY.format(localDate(iso))
export const timeLabel = (iso) => TIME.format(localDate(iso))

export const STATUS_LABEL = {
  booked: 'Booked',
  claimed: 'Rider assigned',
  picked_up: 'On its way',
  delivered: 'Delivered',
  cancelled: 'Cancelled',
}
