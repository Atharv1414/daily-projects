/**
 * The Calderbrook screw: an Archimedes screw turbine on Hebble Weir. Physics is P = ρ g Q H η, with the rules a
 * real abstraction licence imposes: a hands-off flow that always stays in the river, a fish-pass share, a
 * minimum flow to start the screw, a design maximum, and a flood shutdown.
 */

export const RHO = 1000 // kg/m³
export const G = 9.81 // m/s²

export const SCHEME = {
  handsOff: 0.35, // m³/s always left in the river below the weir
  fishPass: 0.15, // m³/s down the fish pass, always
  startFlow: 0.5, // m³/s the screw needs to turn
  designFlow: 3.0, // m³/s maximum through the screw
  nominalHead: 2.6, // m drop at the weir in normal flows
  floodStop: 18, // m³/s: above this the screw is lifted clear of debris
  minRpm: 12,
  maxRpm: 26,
  drivetrain: 0.9, // gearbox and generator
  pricePerKwh: 0.17, // £: blended price from the school's power purchase agreement and export
  fundShare: 0.3, // share of income paid to the community fund
}

/** Screw hydraulic efficiency against fraction of design flow: flat-topped, as screws are. */
export function screwEfficiency(fraction) {
  if (fraction <= 0) return 0
  return 0.86 * (1 - Math.exp(-6 * Math.min(1, fraction)))
}

/** High flows back the tailwater up and steal head. */
export function headAt(q, s = SCHEME) {
  if (q <= 5) return s.nominalHead
  return Math.max(0.8, s.nominalHead - 0.12 * (q - 5))
}

/** Everything the weir is doing at river flow `q`. */
export function weirState(q, s = SCHEME) {
  const flow = Math.max(0, Number(q) || 0)
  const available = flow - s.handsOff - s.fishPass
  let status
  let screw = 0
  if (flow >= s.floodStop) status = 'flood'
  else if (available < s.startFlow) status = 'low'
  else {
    screw = Math.min(available, s.designFlow)
    status = available > s.designFlow ? 'full' : 'running'
  }
  const fraction = screw / s.designFlow
  const head = headAt(flow, s)
  const efficiency = screw > 0 ? screwEfficiency(fraction) * s.drivetrain : 0
  const kw = (RHO * G * screw * head * efficiency) / 1000
  const fish = Math.min(flow, s.fishPass)
  const spill = Math.max(0, flow - screw - fish)
  const rpm = screw > 0 ? s.minRpm + (s.maxRpm - s.minRpm) * fraction : 0
  return { flow, screw, fish, spill, head, efficiency, kw, rpm, status, fraction }
}

export const STATUS_TEXT = {
  low: 'Resting: the river is too low to share, so all of it goes over the weir and down the fish pass.',
  running: 'Turning: the screw takes what the licence allows and the rest goes over the weir.',
  full: 'Flat out: the screw is at its design flow and the surplus spills over the weir.',
  flood: 'Lifted for the flood: the screw is raised clear of debris until the river drops.',
}

/** Generation for a list of daily flows: totals, by month, and how often it ran. */
export function yearlyYield(flows, s = SCHEME) {
  const byMonth = new Map()
  let kwh = 0
  let runningDays = 0
  let fullDays = 0
  for (const { date, q } of flows) {
    const st = weirState(q, s)
    const day = st.kw * 24
    kwh += day
    if (st.screw > 0) runningDays += 1
    if (st.status === 'full') fullDays += 1
    const key = `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, '0')}`
    byMonth.set(key, (byMonth.get(key) ?? 0) + day)
  }
  const peakKw = weirState(s.designFlow + s.handsOff + s.fishPass, s).kw
  const income = kwh * s.pricePerKwh
  return {
    kwh,
    mwh: kwh / 1000,
    months: [...byMonth.entries()].map(([month, v]) => ({ month, mwh: v / 1000 })),
    runningShare: flows.length ? runningDays / flows.length : 0,
    fullShare: flows.length ? fullDays / flows.length : 0,
    peakKw,
    capacityFactor: flows.length ? kwh / (peakKw * 24 * flows.length) : 0,
    income,
    fund: income * s.fundShare,
  }
}

/** Typical homes' electricity, at Ofgem's typical domestic consumption of 2,700 kWh a year. */
export function homesEquivalent(kwh) {
  return kwh / 2700
}

export function formatMonth(key) {
  const [y, m] = key.split('-').map(Number)
  return new Intl.DateTimeFormat('en-GB', { month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, 1)))
}
