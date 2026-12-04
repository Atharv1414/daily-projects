import { useSyncExternalStore } from 'react'

/** Splits "#/plots/12?d=studio" into a path and a query object. */
export function parseHash(hash) {
  const raw = (hash || '').replace(/^#/, '') || '/'
  const [path, qs = ''] = raw.split('?')
  return { path: path.replace(/\/+$/, '') || '/', query: Object.fromEntries(new URLSearchParams(qs)) }
}

export function buildHash(path, query = {}) {
  const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== '')).toString()
  return `#${path}${qs ? `?${qs}` : ''}`
}

/** Matches "/plots/:id" style patterns; returns params or null. */
export function match(pattern, path) {
  const a = pattern.split('/')
  const b = path.split('/')
  if (a.length !== b.length) return null
  const params = {}
  for (let i = 0; i < a.length; i += 1) {
    if (a[i].startsWith(':')) params[a[i].slice(1)] = decodeURIComponent(b[i])
    else if (a[i] !== b[i]) return null
  }
  return params
}

const subscribe = (notify) => {
  window.addEventListener('hashchange', notify)
  return () => window.removeEventListener('hashchange', notify)
}

export function useRoute() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash, () => '')
  return parseHash(hash)
}

/** Rewrites the query without adding a history entry or re-routing: used to keep shareable state in the address. */
export function replaceQuery(path, query) {
  const next = buildHash(path, query)
  if (window.location.hash !== next) window.history.replaceState(null, '', next)
}
