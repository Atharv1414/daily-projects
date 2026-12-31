// The planner's whole state lives after the `#`, so a member can send a firing
// programme to a tutor by pasting a link. Nothing is stored and nothing is sent.

import { limits } from './firing.js'

const ROUTES = ['studio', 'planner', 'glazes', 'diary']

export function encodeProgramme(segments) {
  return segments.map((segment) => `${segment.to}-${segment.rate}-${segment.hold}`).join('_')
}

export function decodeProgramme(text) {
  if (!text) return null
  const segments = text
    .split('_')
    .slice(0, limits.max_segments)
    .map((part) => {
      const [to, rate, hold] = part.split('-').map(Number)
      if (![to, rate, hold].every((value) => Number.isFinite(value))) return null
      return {
        to: Math.min(Math.max(to, 20), limits.max_peak_c),
        rate: Math.min(Math.max(rate, 1), limits.max_rate_c_per_hour),
        hold: Math.min(Math.max(hold, 0), limits.max_hold_minutes),
      }
    })
    .filter(Boolean)
  return segments.length ? segments : null
}

/** Reads `#/planner?p=...&cone=6` into a plain object. */
export function readState(hash = window.location.hash) {
  const raw = hash.replace(/^#\/?/, '')
  const [path, query = ''] = raw.split('?')
  const params = new URLSearchParams(query)
  const route = ROUTES.includes(path) ? path : 'studio'
  return {
    route,
    programme: decodeProgramme(params.get('p')),
    cone: params.get('cone') || '6',
    under: params.get('under') || null,
    over: params.get('over') || null,
    kiln: params.get('kiln') || null,
  }
}

export function writeState({ route, programme, cone, under, over, kiln }) {
  const params = new URLSearchParams()
  if (programme) params.set('p', encodeProgramme(programme))
  if (cone) params.set('cone', cone)
  if (under) params.set('under', under)
  if (over) params.set('over', over)
  if (kiln) params.set('kiln', kiln)
  const query = params.toString()
  return `#/${route}${query ? `?${query}` : ''}`
}

export { ROUTES }
