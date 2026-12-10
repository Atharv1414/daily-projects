/**
 * Will saved seed come true? Mirrors crossing_risk in the API, so that the return form can answer
 * while you type. The API decides; both are tested against contract/examples.json.
 */
export function crossingRisk(rule, { plants, nearest_m: nearest, protected: covered }) {
  const reasons = []
  let level = 'true'
  if (nearest !== null && nearest !== undefined && !covered && nearest < rule.isolation_m) {
    if (rule.pollination === 'self' || nearest >= rule.isolation_m / 2) {
      level = 'check'
      reasons.push(`Another variety flowered ${nearest} m away. We ask for ${rule.isolation_m} m.`)
    } else {
      level = 'crossed'
      const carrier = rule.pollination === 'insect' ? 'Insects' : 'Wind'
      reasons.push(
        `${carrier} will have carried pollen from ${nearest} m away. We ask for ${rule.isolation_m} m or bagged flowers.`,
      )
    }
  }
  if (plants < rule.min_plants) {
    if (level === 'true') level = 'check'
    reasons.push(
      `Seed came from ${plants} ${plants === 1 ? 'plant' : 'plants'}. We ask for ${rule.min_plants} to keep the variety healthy.`,
    )
  }
  return { level, reasons }
}

export const VERDICTS = {
  true: 'This seed should come true. It goes to the desk for a germination test.',
  check: 'We can take this seed, and a librarian will look at it first.',
  crossed: 'This seed has probably crossed, so we cannot lend it. Do grow it yourself and see what comes up.',
}
