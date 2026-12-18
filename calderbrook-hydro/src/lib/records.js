import { GRANTS } from './fund.js'
import { homesEquivalent, yearlyYield } from './hydro.js'
import { generateYear, isoDay } from './river.js'

/** Hydrological years since commissioning in October 2019, generated once and shared by every page. */
export const FIRST_YEAR = 2019
export const LATEST_YEAR = 2025

let cache = null

export function records() {
  if (cache) return cache
  const years = []
  for (let y = FIRST_YEAR; y <= LATEST_YEAR; y += 1) {
    const flows = generateYear(y)
    years.push({ year: y, flows, yield: yearlyYield(flows) })
  }
  const mwh = years.reduce((s, y) => s + y.yield.mwh, 0)
  const fundIn = years.reduce((s, y) => s + y.yield.fund, 0)
  const granted = GRANTS.reduce((s, g) => s + g.amount, 0)
  cache = {
    years,
    latest: years[years.length - 1],
    mwh,
    fundIn,
    granted,
    homes: homesEquivalent(years[years.length - 1].yield.kwh),
    co2Tonnes: (mwh * 1000 * 0.207) / 1000, // DESNZ 2024 UK grid factor, kg CO2e per kWh
    members: 412,
  }
  return cache
}

/** The flow on a given day of the latest year, or null if the date is outside it. */
export function flowOn(iso) {
  return records().latest.flows.find((f) => isoDay(f.date) === iso) ?? null
}
