// Savings goals ("jars"). Dates are ISO yyyy-mm-dd strings; maths is in whole days and pence.

export const GOALS = [
  { id: 'christmas', name: 'Christmas club', hint: 'Locked until 1 November, so it is there when you need it', defaultTarget: 400 },
  { id: 'uniform', name: 'School uniform', hint: 'Shoes, PE kit and a coat for September', defaultTarget: 250 },
  { id: 'rainy', name: 'Rainy-day pot', hint: 'A boiler or a washing machine, without borrowing', defaultTarget: 1000 },
  { id: 'holiday', name: 'Holiday', hint: 'A week away, paid before you go', defaultTarget: 1200 },
]

/** Last year's dividend, paid on savings. Illustrative and never guaranteed. */
export const LAST_DIVIDEND = 0.015

const DAY = 86_400_000

export function parseDate(iso) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(iso ?? '')) return null
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(Date.UTC(y, m - 1, d))
  return date.getUTCFullYear() === y && date.getUTCMonth() === m - 1 && date.getUTCDate() === d ? date : null
}

export function isoDate(date) {
  return date.toISOString().slice(0, 10)
}

export function daysBetween(fromIso, toIso) {
  const a = parseDate(fromIso)
  const b = parseDate(toIso)
  if (!a || !b) return Number.NaN
  return Math.round((b - a) / DAY)
}

/** Number of pay-days of a frequency from the start up to (and including) the target date. */
export function instalments(fromIso, toIso, frequency) {
  const days = daysBetween(fromIso, toIso)
  if (!Number.isFinite(days) || days <= 0) return 0
  if (frequency === 'weekly') return Math.floor(days / 7) + 1
  if (frequency === 'fortnightly') return Math.floor(days / 14) + 1
  const a = parseDate(fromIso)
  const b = parseDate(toIso)
  let months = (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + (b.getUTCMonth() - a.getUTCMonth())
  if (b.getUTCDate() < a.getUTCDate()) months -= 1
  return months + 1
}

/**
 * How much to put away each pay-day to reach the target, given what is already saved.
 * Rounded up to the next 50p because people save round numbers.
 */
export function plan({ target, saved = 0, from, by, frequency = 'weekly' }) {
  const errors = []
  if (!(target > 0)) errors.push('Enter how much you want to save.')
  if (target > 50_000) errors.push('Goals over £50,000 need a chat with us.')
  if (saved < 0) errors.push('Already saved cannot be negative.')
  const n = instalments(from, by, frequency)
  if (!parseDate(by)) errors.push('Choose a date for your goal.')
  else if (n <= 0) errors.push('Pick a date after today.')
  if (errors.length) return { ok: false, errors }

  const remaining = Math.max(0, Math.round((target - saved) * 100))
  const each = remaining === 0 ? 0 : Math.ceil(remaining / n / 50) * 50
  const days = daysBetween(from, by)
  // Dividend: average balance (roughly half the final pot plus what is already there) for the time saved.
  const averageBalance = Math.round(saved * 100 + remaining / 2)
  const dividend = Math.round(averageBalance * LAST_DIVIDEND * (days / 365))
  return { ok: true, instalments: n, each, remaining, dividend, reached: remaining === 0 }
}

/** Fill levels for the jar drawing: what is saved now and what each future instalment adds. */
export function jarLevels(target, saved, each, n, steps = 6) {
  const t = Math.max(1, target * 100)
  const now = Math.min(1, (saved * 100) / t)
  const marks = []
  for (let i = 1; i <= steps; i += 1) {
    const k = Math.round((n * i) / steps)
    marks.push({ k, level: Math.min(1, (saved * 100 + each * k) / t) })
  }
  return { now, marks }
}
