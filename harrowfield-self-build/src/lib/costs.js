import { SITE } from '../data/site.js'

export const PV_COST_PER_KWP = 1_350
export const IMPORT_PRICE = 0.245
export const EXPORT_PRICE = 0.15
export const SELF_USE = 0.4

/**
 * Stamp Duty Land Tax on a bare plot: land with no dwelling on it is charged at non-residential rates
 * (0% to £150,000, 2% to £250,000, 5% above), not the residential bands.
 */
export function plotSdlt(price) {
  const band = (from, to, rate) => Math.max(0, Math.min(price, to) - from) * rate
  return Math.round(band(150_000, 250_000, 0.02) + band(250_000, Infinity, 0.05))
}

/** How far a roof slope faces from due south, 0–180°. */
export function offSouth(bearingDeg) {
  const d = Math.abs((((bearingDeg - 180) % 360) + 540) % 360 - 180)
  return d
}

/** Annual PV output relative to a south-facing 35° roof: east/west about 80%, north about 55%. */
export function orientationFactor(bearingDeg) {
  const d = offSouth(bearingDeg)
  return d <= 90 ? 1 - 0.2 * (d / 90) ** 2 : 0.8 - 0.25 * ((d - 90) / 90)
}

/** The two roof slopes face along the plot axis (ridge across) or to the sides (ridge deep); turning swaps them. */
export function roofBearings(plot, design, turned) {
  const ridgeAcross = (design.ridge === 'across') !== turned
  const b = ridgeAcross ? plot.gardenBearing : plot.gardenBearing + 90
  return [((b % 360) + 360) % 360, (((b + 180) % 360) + 360) % 360]
}

export function solar(plot, design, turned, kwp) {
  const best = Math.max(...roofBearings(plot, design, turned).map(orientationFactor))
  const kwh = Math.round(kwp * 980 * best)
  const saving = Math.round(kwh * SELF_USE * IMPORT_PRICE + kwh * (1 - SELF_USE) * EXPORT_PRICE)
  return { kwp, factor: best, kwh, saving, cost: Math.round(kwp * PV_COST_PER_KWP) }
}

/**
 * A self-build budget in pounds. Build cost is GIA × the spec's rate × the design's complexity factor. New homes are
 * zero-rated for VAT, so figures are VAT-free; the CIL self-build exemption is shown as a saving, because it is lost
 * if the form is not filed before work starts.
 */
export function estimate(plot, design, bedrooms, specRate, turned, kwp) {
  const variant = design.variants[bedrooms]
  const build = Math.round(variant.gia * specRate * design.factor)
  const pv = solar(plot, design, turned, kwp)
  const contingency = Math.round((build + pv.cost) * 0.1)
  const sdlt = plotSdlt(plot.price)
  const fees = [
    { label: 'Pattern-book design adapted to your plot', amount: 9_500 },
    { label: 'Structural engineer', amount: 2_400 },
    { label: 'Building Control', amount: 1_850 },
    { label: '10-year structural warranty', amount: Math.round(build * 0.011) },
    { label: 'Site insurance', amount: 1_200 },
    { label: 'Conveyancing', amount: 1_500 },
  ]
  const lines = [
    { group: 'Land', label: `Plot ${plot.id}, serviced`, amount: plot.price },
    { group: 'Land', label: 'Stamp Duty Land Tax (non-residential rates)', amount: sdlt },
    { group: 'Build', label: `${design.name}, ${bedrooms} bed, ${variant.gia} m²`, amount: build },
    ...(kwp > 0 ? [{ group: 'Build', label: `${kwp} kWp solar PV`, amount: pv.cost }] : []),
    ...fees.map((f) => ({ group: 'Fees', ...f })),
    { group: 'Risk', label: 'Contingency, 10% of build', amount: contingency },
  ]
  const total = lines.reduce((s, l) => s + l.amount, 0)
  const cilSaving = Math.round(variant.gia * SITE.cilRatePerM2)

  // Self-build mortgages release money in arrears at each stage, so a cash buffer is needed between stages.
  const shares = [['Foundations', 0.15, 5], ['Wall plate', 0.25, 7], ['Watertight', 0.25, 9], ['First fix', 0.15, 11], ['Completion', 0.2, 13]]
  const buildAndPv = build + pv.cost
  const stages = [
    { label: 'Plot purchase', month: 0, amount: plot.price + sdlt + 1_500 },
    { label: 'Design and approvals', month: 2, amount: fees.filter((f) => f.label !== 'Conveyancing').reduce((s, f) => s + f.amount, 0) },
    ...shares.map(([label, share, month]) => ({ label, month, amount: Math.round(buildAndPv * share) })),
  ]
  const drift = buildAndPv - shares.reduce((s, [, share]) => s + Math.round(buildAndPv * share), 0)
  stages.at(-1).amount += drift
  return { lines, total, build, contingency, sdlt, cilSaving, pv, stages, perM2: Math.round(total / variant.gia) }
}

const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP', maximumFractionDigits: 0 })
export const formatGbp = (n) => gbp.format(n)
