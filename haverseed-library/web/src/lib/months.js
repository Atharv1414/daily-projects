export const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

export const inRange = (range, month) => Boolean(range) && month >= range[0] && month <= range[1]

export const canSow = (variety, month) => inRange(variety.sow.indoors, month) || inRange(variety.sow.outdoors, month)

export function rangeText(range) {
  if (!range) return null
  const [from, to] = range.map((m) => MONTHS[m - 1])
  return from === to ? from : `${from} to ${to}`
}

/** "2026-10-04" to "4 October 2026", without time zones getting involved. */
export function longDate(iso) {
  const [year, month, day] = iso.split('-').map(Number)
  return `${day} ${MONTHS[month - 1]} ${year}`
}
