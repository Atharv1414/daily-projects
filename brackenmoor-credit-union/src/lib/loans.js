// Loan maths. All money is handled in pence (integers) and only formatted at the edge.

/** The union's own rate card. Credit unions charge a monthly rate on the reducing balance, with no fees. */
export const RATE_BANDS = [
  { from: 100, to: 1499, monthlyRate: 0.02, label: 'Small loans' },
  { from: 1500, to: 4999, monthlyRate: 0.0125, label: 'Mid-size loans' },
  { from: 5000, to: 15000, monthlyRate: 0.0069, label: 'Larger loans' },
]

/** The legal ceiling for a British credit union: 3% a month (42.6% APR). */
export const LEGAL_MAX_MONTHLY = 0.03

export const LIMITS = { minAmount: 100, maxAmount: 15000, minMonths: 3, maxMonths: 60 }

export function bandFor(amountPounds) {
  return RATE_BANDS.find((b) => amountPounds >= b.from && amountPounds <= b.to) ?? null
}

/** APR for a monthly rate with no fees: (1 + r)^12 - 1. */
export function aprFromMonthly(monthlyRate) {
  return (1 + monthlyRate) ** 12 - 1
}

export function monthlyFromApr(apr) {
  return (1 + apr) ** (1 / 12) - 1
}

/** Level monthly repayment (in pence, rounded up to the next penny) that clears the loan in n months. */
export function levelPayment(principalPence, monthlyRate, months) {
  if (months <= 0) throw new RangeError('months must be positive')
  if (monthlyRate === 0) return Math.ceil(principalPence / months)
  const factor = (monthlyRate * (1 + monthlyRate) ** months) / ((1 + monthlyRate) ** months - 1)
  return Math.ceil(principalPence * factor)
}

/**
 * A repayment schedule where every month but the last pays the level amount and the last clears the
 * remaining balance exactly, so the totals always reconcile to the penny.
 */
export function schedule(principalPence, monthlyRate, months) {
  const payment = levelPayment(principalPence, monthlyRate, months)
  const rows = []
  let balance = principalPence
  for (let month = 1; month <= months; month += 1) {
    const interest = Math.round(balance * monthlyRate)
    const due = month === months ? balance + interest : Math.min(payment, balance + interest)
    const principal = due - interest
    balance -= principal
    rows.push({ month, payment: due, interest, principal, balance })
    if (balance <= 0) break
  }
  return rows
}

export function summarise(rows, principalPence) {
  const totalRepaid = rows.reduce((s, r) => s + r.payment, 0)
  return {
    months: rows.length,
    monthlyPayment: rows[0]?.payment ?? 0,
    totalRepaid,
    totalInterest: totalRepaid - principalPence,
  }
}

/** The union's quote for an amount and term, or the reasons it cannot be offered. */
export function quote(amountPounds, months) {
  const errors = []
  if (!Number.isFinite(amountPounds) || amountPounds < LIMITS.minAmount || amountPounds > LIMITS.maxAmount) {
    errors.push(`Choose an amount between £${LIMITS.minAmount} and £${LIMITS.maxAmount.toLocaleString('en-GB')}.`)
  }
  if (!Number.isInteger(months) || months < LIMITS.minMonths || months > LIMITS.maxMonths) {
    errors.push(`Choose a term between ${LIMITS.minMonths} and ${LIMITS.maxMonths} months.`)
  }
  if (errors.length) return { ok: false, errors }
  const band = bandFor(amountPounds)
  const principal = Math.round(amountPounds * 100)
  const rows = schedule(principal, band.monthlyRate, months)
  return { ok: true, band, apr: aprFromMonthly(band.monthlyRate), rows, ...summarise(rows, principal) }
}

/**
 * High-cost short-term credit at the FCA price cap: interest and fees no more than 0.8% of the amount
 * outstanding per day, and the total cost never more than 100% of the amount borrowed.
 * Modelled as equal monthly capital repayments with interest charged daily at the cap (30.4 days a month).
 */
export function paydayAtCap(principalPence, months) {
  const capital = principalPence / months
  let balance = principalPence
  let cost = 0
  for (let m = 0; m < months; m += 1) {
    cost += balance * 0.008 * 30.4
    balance -= capital
  }
  const capped = Math.min(Math.round(cost), principalPence)
  return { totalRepaid: principalPence + capped, totalInterest: capped, hitTotalCap: cost >= principalPence }
}

/** An amortising product at a quoted APR (a credit card paid off in equal instalments, an overdraft cleared monthly). */
export function atApr(principalPence, apr, months) {
  const rows = schedule(principalPence, monthlyFromApr(apr), months)
  return summarise(rows, principalPence)
}

export const COMPARISONS = [
  { id: 'union', name: 'Brackenmoor Credit Union', note: 'Rate card above' },
  { id: 'card', name: 'Typical credit card', note: '24.9% APR, cleared in equal payments', apr: 0.249 },
  { id: 'overdraft', name: 'Arranged overdraft', note: '39.9% EAR, cleared in equal payments', apr: 0.399 },
  { id: 'payday', name: 'Short-term lender at the FCA cap', note: '0.8% a day, capped at 100% of the loan' },
]

/** Total repaid for each product on the same amount and term, cheapest first. */
export function compare(amountPounds, months) {
  const principal = Math.round(amountPounds * 100)
  const union = quote(amountPounds, months)
  if (!union.ok) return []
  const rows = COMPARISONS.map((c) => {
    let result
    if (c.id === 'union') result = union
    else if (c.id === 'payday') result = paydayAtCap(principal, months)
    else result = atApr(principal, c.apr, months)
    return { ...c, totalRepaid: result.totalRepaid, totalInterest: result.totalInterest, capped: Boolean(result.hitTotalCap) }
  })
  return rows.sort((a, b) => a.totalRepaid - b.totalRepaid)
}

/** A very rough affordability rule of thumb used for the "could I afford it?" nudge, never a decision. */
export function affordability(monthlyPaymentPence, monthlyIncomePounds, monthlyOutgoingsPounds) {
  const spare = Math.round((monthlyIncomePounds - monthlyOutgoingsPounds) * 100)
  if (!Number.isFinite(spare)) return { level: 'unknown', spare: 0 }
  if (spare <= 0) return { level: 'stretched', spare }
  const share = monthlyPaymentPence / spare
  if (share <= 0.35) return { level: 'comfortable', spare }
  if (share <= 0.7) return { level: 'tight', spare }
  return { level: 'stretched', spare }
}
