/** Mirrors science.py in the API. Both are tested against contract/examples.json. */

/** Probability that `wanted` or more of `sown` seeds come up. */
export function chanceOfAtLeast(wanted, sown, germination) {
  if (wanted <= 0) return 1
  if (wanted > sown) return 0
  const p = Math.min(1, Math.max(0, germination))
  if (p === 1) return 1
  // Each binomial term from the one before, so no factorial ever overflows.
  let term = (1 - p) ** sown
  let miss = term
  for (let k = 1; k < wanted; k += 1) {
    term *= ((sown - k + 1) / k) * (p / (1 - p))
    miss += term
  }
  return Math.max(0, 1 - miss)
}

/** Fewest seeds that give at least `plants` seedlings, nine times in ten. */
export function seedsToSow(plants, germination, confidence = 0.9, limit = 200) {
  if (plants <= 0) return 0
  for (let sown = plants; sown <= limit; sown += 1) {
    if (chanceOfAtLeast(plants, sown, germination) >= confidence) return sown
  }
  return limit
}
