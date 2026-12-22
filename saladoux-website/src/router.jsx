import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const RouterContext = createContext(null)
export const useRouter = () => useContext(RouterContext)

/** Real addresses through the History API. The server renders the first page; this takes over after that. */
export function RouterProvider({ url, search, children }) {
  const [place, setPlace] = useState({ path: url, search })
  const read = useCallback(() => setPlace({ path: window.location.pathname, search: window.location.search }), [])
  useEffect(() => {
    window.addEventListener('popstate', read)
    return () => window.removeEventListener('popstate', read)
  }, [read])
  const go = useCallback((to, { replace = false } = {}) => {
    window.history[replace ? 'replaceState' : 'pushState'](null, '', to)
    read()
  }, [read])
  const value = useMemo(() => ({ ...place, query: Object.fromEntries(new URLSearchParams(place.search)), go }), [place, go])
  return <RouterContext value={value}>{children}</RouterContext>
}

/** A normal link that changes page without a reload, leaving new tabs and modified clicks to the browser. */
export function Link({ to, children, ...rest }) {
  const { path, go } = useRouter()
  const onClick = (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    go(to)
  }
  return <a href={to} onClick={onClick} aria-current={path === to ? 'page' : undefined} {...rest}>{children}</a>
}
