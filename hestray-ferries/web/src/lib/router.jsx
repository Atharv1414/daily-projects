import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'

const RouterContext = createContext(null)

function current() {
  return { path: window.location.pathname, search: window.location.search }
}

export function RouterProvider({ children }) {
  const [location, setLocation] = useState(current)

  useEffect(() => {
    const onPop = () => setLocation(current())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const navigate = useCallback((to, { replace = false } = {}) => {
    const method = replace ? 'replaceState' : 'pushState'
    window.history[method](null, '', to)
    setLocation(current())
    if (!replace) {
      window.scrollTo(0, 0)
      // Move focus to the new page's heading so screen readers announce the change.
      requestAnimationFrame(() => document.querySelector('main h1')?.focus())
    }
  }, [])

  const value = useMemo(() => ({ ...location, navigate }), [location, navigate])
  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
}

export function useRouter() {
  return useContext(RouterContext)
}

export function Link({ to, children, className, nav = false, ...rest }) {
  const { navigate, path } = useRouter()
  const active = to === '/' ? path === '/' : path.startsWith(to.split('?')[0])
  return (
    <a
      href={to}
      className={className}
      aria-current={nav && active ? 'page' : undefined}
      onClick={(event) => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return
        event.preventDefault()
        navigate(to)
      }}
      {...rest}
    >
      {children}
    </a>
  )
}
