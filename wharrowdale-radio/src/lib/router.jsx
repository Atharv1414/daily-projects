import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const RouterContext = createContext(null)

function current() {
  return { path: window.location.pathname, search: window.location.search }
}

/** A small History API router: enough for six pages and shareable query strings, with no dependency. */
export function RouterProvider({ children }) {
  const [location, setLocation] = useState(current)

  useEffect(() => {
    const onPop = () => setLocation(current())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const navigate = useCallback((to, { replace = false } = {}) => {
    const url = new URL(to, window.location.origin)
    window.history[replace ? 'replaceState' : 'pushState'](null, '', url.pathname + url.search + url.hash)
    setLocation({ path: url.pathname, search: url.search })
  }, [])

  const value = useMemo(() => {
    const query = new URLSearchParams(location.search)
    const setQuery = (updates, options = { replace: true }) => {
      const next = new URLSearchParams(location.search)
      for (const [key, val] of Object.entries(updates)) {
        if (val === null || val === undefined || val === '' || (Array.isArray(val) && val.length === 0)) next.delete(key)
        else next.set(key, Array.isArray(val) ? val.join(',') : String(val))
      }
      const search = next.toString()
      navigate(location.path + (search ? `?${search}` : ''), options)
    }
    return { path: location.path, query, navigate, setQuery }
  }, [location, navigate])

  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
}

export function useRouter() {
  const router = useContext(RouterContext)
  if (!router) throw new Error('useRouter must be used inside RouterProvider')
  return router
}

/** Matches "/shows/:slug" style patterns. Returns params or null. */
export function matchPath(pattern, path) {
  const a = pattern.split('/').filter(Boolean)
  const b = path.replace(/\/+$/, '').split('/').filter(Boolean)
  if (a.length !== b.length) return null
  const params = {}
  for (let i = 0; i < a.length; i++) {
    if (a[i].startsWith(':')) params[a[i].slice(1)] = decodeURIComponent(b[i])
    else if (a[i] !== b[i]) return null
  }
  return params
}

export function Link({ to, children, onClick, ...rest }) {
  const { navigate } = useRouter()
  const handle = (event) => {
    onClick?.(event)
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(to)
  }
  return (
    <a href={to} onClick={handle} {...rest}>
      {children}
    </a>
  )
}
