/** Grants from the community fund since the first full year of generation. All fictional. */
export const CATEGORIES = {
  warmth: 'Warm homes',
  young: 'Young people',
  river: 'River and wildlife',
  town: 'Town and halls',
}

export const GRANTS = [
  { id: 'g01', year: 2020, category: 'warmth', amount: 2400, to: 'Hebbleford Warm Homes Group', what: 'Draught-proofing kits fitted in 40 terraced houses on Mill Bank' },
  { id: 'g02', year: 2020, category: 'young', amount: 900, to: 'Hebbleford Primary School', what: 'A classroom kit for measuring the river, used every summer term since' },
  { id: 'g03', year: 2020, category: 'river', amount: 1500, to: 'Upper Calder Rivers Trust', what: 'Eel and elver counts at the new fish pass for three seasons' },
  { id: 'g04', year: 2021, category: 'town', amount: 3200, to: 'St Anne’s Hall', what: 'Loft insulation and LED lighting; the hall’s bills fell by a third' },
  { id: 'g05', year: 2021, category: 'warmth', amount: 2800, to: 'Hebbleford Warm Homes Group', what: 'Home energy visits for 64 households in fuel poverty' },
  { id: 'g06', year: 2021, category: 'young', amount: 1200, to: 'Calder Scouts', what: 'Canoe training and a safety boat for river sessions' },
  { id: 'g07', year: 2022, category: 'river', amount: 2100, to: 'Friends of Hebble Woods', what: 'Tree planting along 600 m of eroding bank above the weir' },
  { id: 'g08', year: 2022, category: 'warmth', amount: 4100, to: 'Hebbleford Warm Homes Group', what: 'Emergency heating grants in the winter of the price cap rise' },
  { id: 'g09', year: 2022, category: 'town', amount: 1800, to: 'Hebbleford Library Friends', what: 'A “warm space” with tea and Wi-Fi three afternoons a week' },
  { id: 'g10', year: 2022, category: 'young', amount: 1600, to: 'Calder Valley High School', what: 'Two A-level physics trips to the weir and a data logger' },
  { id: 'g11', year: 2023, category: 'town', amount: 5200, to: 'Mill Bank Community Centre', what: 'An air-source heat pump to replace a 30-year-old oil boiler' },
  { id: 'g12', year: 2023, category: 'river', amount: 1300, to: 'Upper Calder Rivers Trust', what: 'Removing Himalayan balsam from the river corridor' },
  { id: 'g13', year: 2023, category: 'warmth', amount: 3600, to: 'Hebbleford Warm Homes Group', what: 'Secondary glazing for 22 listed weavers’ cottages' },
  { id: 'g14', year: 2023, category: 'young', amount: 2000, to: 'Hebbleford Youth Club', what: 'Paid summer placements helping with weir maintenance' },
  { id: 'g15', year: 2024, category: 'town', amount: 2600, to: 'Hebbleford Cricket Club', what: 'Solar panels on the pavilion roof' },
  { id: 'g16', year: 2024, category: 'river', amount: 2800, to: 'Friends of Hebble Woods', what: 'Leaky dams on the moorland tributary to slow the flow in storms' },
  { id: 'g17', year: 2024, category: 'warmth', amount: 3900, to: 'Hebbleford Warm Homes Group', what: 'Insulation for 18 homes on the Bankfield estate' },
  { id: 'g18', year: 2024, category: 'young', amount: 1500, to: 'Hebbleford Primary School', what: 'An after-school “build a water wheel” club' },
  { id: 'g19', year: 2025, category: 'town', amount: 4400, to: 'St Anne’s Hall', what: 'Accessible toilet and ramp, so the hall can host the surgery’s flu clinics' },
  { id: 'g20', year: 2025, category: 'river', amount: 2200, to: 'Upper Calder Rivers Trust', what: 'Water-quality sensors above and below the town' },
  { id: 'g21', year: 2025, category: 'warmth', amount: 4300, to: 'Hebbleford Warm Homes Group', what: 'Heat-pump advice sessions and 12 subsidised surveys' },
  { id: 'g22', year: 2025, category: 'young', amount: 1700, to: 'Calder Scouts', what: 'Bat detectors and a night walk programme by the river' },
  { id: 'g23', year: 2026, category: 'town', amount: 3100, to: 'Hebbleford Food Co-op', what: 'An efficient chiller cabinet for fresh produce' },
  { id: 'g24', year: 2026, category: 'warmth', amount: 4600, to: 'Hebbleford Warm Homes Group', what: 'Winter fuel top-ups for 90 households, paid through the surgery' },
  { id: 'g25', year: 2026, category: 'river', amount: 1900, to: 'Friends of Hebble Woods', what: 'Otter holts and a camera trap above the fish pass' },
  { id: 'g26', year: 2026, category: 'young', amount: 2300, to: 'Calder Valley High School', what: 'A Year 10 engineering project on the screw’s gearbox' },
]

export const YEARS = [...new Set(GRANTS.map((g) => g.year))].sort((a, b) => a - b)

export function filterGrants(grants, { category, year, q } = {}) {
  const text = (q ?? '').trim().toLowerCase()
  return grants.filter((g) =>
    (!category || g.category === category)
    && (!year || g.year === Number(year))
    && (!text || `${g.to} ${g.what}`.toLowerCase().includes(text)))
}

/** Totals by year and category, for the stacked bars. */
export function totalsByYear(grants) {
  return YEARS.map((year) => {
    const row = { year, total: 0 }
    for (const key of Object.keys(CATEGORIES)) row[key] = 0
    for (const g of grants.filter((x) => x.year === year)) {
      row[g.category] += g.amount
      row.total += g.amount
    }
    return row
  })
}
