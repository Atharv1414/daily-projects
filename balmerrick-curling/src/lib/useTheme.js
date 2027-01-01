import { useEffect, useState } from 'react'

const KEY = 'balmerrick-theme'
const stored = () => {
  try {
    return window.localStorage.getItem(KEY)
  } catch {
    return null // Storage can be switched off; the site then follows the system.
  }
}

/** Follows the system until the visitor chooses for themselves. */
export function useTheme() {
  const [choice, setChoice] = useState(stored)
  const [systemDark, setSystemDark] = useState(() => window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false)

  useEffect(() => {
    const query = window.matchMedia?.('(prefers-color-scheme: dark)')
    const update = () => setSystemDark(query.matches)
    query?.addEventListener('change', update)
    return () => query?.removeEventListener('change', update)
  }, [])

  const dark = choice ? choice === 'dark' : systemDark
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  }, [dark])

  const toggle = () => {
    const next = dark ? 'light' : 'dark'
    setChoice(next)
    try {
      window.localStorage.setItem(KEY, next)
    } catch {
      // Nothing to do: the choice lasts until the page is closed.
    }
  }
  return { dark, toggle }
}
