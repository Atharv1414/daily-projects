import { useSyncExternalStore } from 'react'

/** Splits "#/borrow?amount=500" into a path and a query object. */
export function parseHash(hash) {
  const raw = (hash || '').replace(/^#/, '') || '/'
  const [path, qs = ''] = raw.split('?')
  return { path: path.replace(/\/+$/, '') || '/', query: Object.fromEntries(new URLSearchParams(qs)) }
}

export function buildHash(path, query = {}) {
  const qs = new URLSearchParams(Object.entries(query).filter(([, v]) => v !== undefined && v !== null && v !== '')).toString()
  return `#${path}${qs ? `?${qs}` : ''}`
}

/** Matches "/help/:topic" style patterns; returns params or null. */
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

/** Navigates to a new route (adds a history entry). */
export function go(path, query) {
  window.location.hash = buildHash(path, query).slice(1)
}

/** Rewrites the query in place (no history entry) and lets the router re-read it: for filters and sliders. */
export function setQuery(path, query) {
  replaceQuery(path, query)
  window.dispatchEvent(new HashChangeEvent('hashchange'))
}
