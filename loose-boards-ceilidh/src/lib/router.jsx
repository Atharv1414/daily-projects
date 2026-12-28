/**
 * A very small History API router: the address bar is the source of truth, so every view
 * (including filters, tabs and the shopping list) can be bookmarked and shared.
 */
import { useEffect, useState } from 'react'

function read() {
  return { path: window.location.pathname, search: window.location.search }
}

export function navigate(to, { replace = false } = {}) {
  window.history[replace ? 'replaceState' : 'pushState']({}, '', to)
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function useLocation() {
  const [location, setLocation] = useState(read)
  useEffect(() => {
    const onChange = () => setLocation(read())
    window.addEventListener('popstate', onChange)
    return () => window.removeEventListener('popstate', onChange)
  }, [])
  return location
}

export function useSearchParam(name) {
  const { search } = useLocation()
  return new URLSearchParams(search).get(name)
}

/** Updates one query parameter without adding a history entry for every keystroke. */
export function setSearchParam(name, value) {
  const params = new URLSearchParams(window.location.search)
  if (value === null || value === undefined || value === '') params.delete(name)
  else params.set(name, value)
  const query = params.toString()
  navigate(`${window.location.pathname}${query ? `?${query}` : ''}`, { replace: true })
}

export function Link({ to, children, ...props }) {
  const onClick = (event) => {
    if (event.defaultPrevented || event.button !== 0) return
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    navigate(to)
  }
  return (
    <a href={to} onClick={onClick} {...props}>
      {children}
    </a>
  )
}
