import { size, TENSION } from './yoke.js'

/**
 * Turns a counted swatch into a tension and says what it does to the jumper.
 * Counting more than 10 cm is allowed, because it is more accurate.
 */
export function measure({ stitches, rounds, across, wanted, sizeId }) {
  const per10 = (stitches / across) * 10
  const rows10 = (rounds / across) * 10
  const chest = size(sizeId).chest
  const actual = (chest * wanted) / per10
  const off = actual - chest
  let advice = 'That is close enough. Cast on.'
  if (Math.abs(off) >= 2) {
    const steps = Math.min(4, Math.max(1, Math.round(Math.abs(per10 - wanted) / 1.5)))
    advice = `Try a needle ${(steps * 0.25).toFixed(2).replace(/0$/, '')} mm ${off > 0 ? 'smaller' : 'bigger'}, or keep your needles and use your own tension in the designer.`
  }
  const clamp = (n, low, high) => Math.min(high, Math.max(low, Math.round(n)))
  return {
    per10, rows10, chest, actual, off, advice,
    usable: per10 >= TENSION.minStitches && per10 <= TENSION.maxStitches && rows10 >= TENSION.minRounds && rows10 <= TENSION.maxRounds,
    tension: `${clamp(per10, TENSION.minStitches, TENSION.maxStitches)}x${clamp(rows10, TENSION.minRounds, TENSION.maxRounds)}`,
  }
}

/** Returns a message for each field that cannot be used. */
export function validate(values) {
  const errors = {}
  const check = (key, low, high, text) => {
    const n = Number(values[key])
    if (values[key] === '' || !Number.isFinite(n) || n < low || n > high) errors[key] = text
  }
  check('across', 5, 30, 'Measure between 5 and 30 cm of knitting.')
  check('stitches', 5, 150, 'Count the stitches: a number from 5 to 150.')
  check('rounds', 5, 200, 'Count the rounds: a number from 5 to 200.')
  return errors
}
