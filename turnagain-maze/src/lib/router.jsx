import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const Router = createContext(null)
const read = () => ({ path: window.location.pathname.replace(/(.)\/$/, '$1'), search: window.location.search })

/** Just enough routing for a handful of pages: links, back and forward, and state kept in the address. */
export function RouterProvider({ children }) {
  const [place, setPlace] = useState(read)

  useEffect(() => {
    const update = () => setPlace(read())
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])

  const go = useCallback((to, { replace = false } = {}) => {
    window.history[replace ? 'replaceState' : 'pushState'](null, '', to)
    setPlace(read())
    if (!replace) window.scrollTo(0, 0)
  }, [])

  const value = useMemo(() => ({ ...place, params: new URLSearchParams(place.search), go }), [place, go])
  return <Router.Provider value={value}>{children}</Router.Provider>
}

export const useRouter = () => useContext(Router)

export function Link({ to, children, ...rest }) {
  const { path, go } = useRouter()
  const follow = (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    go(to)
  }
  return (
    <a href={to} onClick={follow} aria-current={path === to.split('?')[0] ? 'page' : undefined} {...rest}>
      {children}
    </a>
  )
}
