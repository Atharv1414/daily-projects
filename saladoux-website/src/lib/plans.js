import { PLAN_LENGTHS, PLANS } from './cafe.js'
import { addDays, CLOSURES, hoursOn } from './hours.js'

export const planById = (id) => PLANS.find((p) => p.id === id) ?? null
/** The days Saladoux is open: Tuesday to Saturday. */
export const WEEKDAYS = [
  [2, 'Tue'],
  [3, 'Wed'],
  [4, 'Thu'],
  [5, 'Fri'],
  [6, 'Sat'],
]
/** Orders for a plan close two days before the first lunch, so the kitchen can shop. */
export const LEAD_DAYS = 2

/** Price of a plan in pence: lunches x price x weeks, less the longer-plan discount. */
export function planPrice(planId, weeks) {
  const plan = planById(planId)
  const length = PLAN_LENGTHS.find((l) => l.weeks === weeks)
  if (!plan || !length) throw new Error('unknown plan or length')
  const full = plan.lunches * plan.perLunch * weeks
  const total = Math.round(full * (1 - length.discount))
  return { full, total, saving: full - total, perLunch: Math.round(total / (plan.lunches * weeks)), lunches: plan.lunches * weeks }
}

const weekday = (iso) => {
  const [y, m, d] = iso.split('-').map(Number)
  return ((new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7) + 1
}

/**
 * Every lunch date of a plan: on the chosen weekdays, starting from the first chosen day at least
 * LEAD_DAYS after `today`, until the plan's lunches are used up. Weeks the customer skips (1-based)
 * and days the café is shut are passed over, so they still get every lunch they paid for.
 */
export function schedule(today, days, weeks, skipped = [], closures = CLOSURES) {
  const chosen = [...new Set(days)].sort((a, b) => a - b)
  if (chosen.length === 0 || weeks < 1) return []
  let date = addDays(today, LEAD_DAYS)
  while (!chosen.includes(weekday(date))) date = addDays(date, 1)
  const monday = addDays(date, 1 - weekday(date))
  const target = weeks * chosen.length
  const out = []
  for (let i = 0; out.length < target && i < 400; i += 1, date = addDays(date, 1)) {
    if (!chosen.includes(weekday(date))) continue
    const week = Math.floor(daysBetween(monday, date) / 7) + 1
    if (skipped.includes(week) || !hoursOn(date, closures)) continue
    out.push({ date, week })
  }
  return out
}

function daysBetween(a, b) {
  const t = (iso) => Date.UTC(...iso.split('-').map((v, i) => Number(v) - (i === 1 ? 1 : 0)))
  return Math.round((t(b) - t(a)) / 86_400_000)
}

export function validatePlan({ plan, days }) {
  const p = planById(plan)
  if (!p) return ['Choose a plan.']
  if (days.length !== p.lunches) return [`Choose ${p.lunches} days for your lunches (${days.length} chosen).`]
  return []
}
