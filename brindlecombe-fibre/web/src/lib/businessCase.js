/**
 * The build decision, mirrored from api/src/brindlecombe_fibre/domain.py. The contract's
 * business_case_examples are checked against both implementations, so they cannot drift.
 */
export const RULES = {
  take_up_threshold: 0.35,
  funding_threshold: 0.5,
  months_counted: 24,
  gross_margin: 0.6,
}

const ceil = (x) => Math.ceil(x - 1e-9)
const round4 = (x) => Math.round(x * 10000) / 10000

export function pledgeValue(monthlyPence, voucherPence, rules = RULES) {
  return voucherPence + Math.round(monthlyPence * rules.months_counted * rules.gross_margin)
}

export function buildCase({ premises, pledged, monthly_pence, vouchers_pence, build_cost_pence }, rules = RULES) {
  if (premises <= 0) throw new Error('an area needs at least one premise')
  if (build_cost_pence <= 0) throw new Error('build cost must be positive')
  const value = pledgeValue(monthly_pence, vouchers_pence, rules)
  const pledgesStillNeeded = Math.max(0, ceil(rules.take_up_threshold * premises) - pledged)
  const valueStillNeeded = Math.max(0, ceil(rules.funding_threshold * build_cost_pence) - value)
  return {
    take_up: round4(pledged / premises),
    funding: round4(value / build_cost_pence),
    pledged_value_pence: value,
    take_up_met: pledgesStillNeeded === 0,
    funding_met: valueStillNeeded === 0,
    go: pledgesStillNeeded === 0 && valueStillNeeded === 0,
    pledges_still_needed: pledgesStillNeeded,
    value_still_needed_pence: valueStillNeeded,
  }
}

/** What one more pledge does to an area, as the API would compute it. */
export function previewPledge(area, plan, voucherPence) {
  const before = buildCase({
    premises: area.premises,
    pledged: area.pledged,
    monthly_pence: 0,
    vouchers_pence: area.pledged_value_pence,
    build_cost_pence: area.build_cost_pence,
  })
  const after = buildCase({
    premises: area.premises,
    pledged: area.pledged + 1,
    monthly_pence: 0,
    vouchers_pence: area.pledged_value_pence + pledgeValue(plan.monthly_pence, voucherPence),
    build_cost_pence: area.build_cost_pence,
  })
  return { before, after, triggers: area.status === 'gathering' && !before.go && after.go }
}
