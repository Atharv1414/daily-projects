import { buildWeek } from '../lib/schedule.js'
import { SHOWS } from './shows.js'

export const WEEK = buildWeek(SHOWS)
export const SHOWS_BY_SLUG = Object.fromEntries(SHOWS.map((s) => [s.slug, s]))

/** Colour family for a show: mostly talk, mostly music, or the unattended overnight playlist. */
export function toneOf(show) {
  if (show.genre === 'automated') return 'overnight'
  return show.speech >= 0.5 ? 'speech' : 'music'
}
