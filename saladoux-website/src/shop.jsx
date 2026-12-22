import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { api } from './api.js'

const ShopContext = createContext(null)
/** The live menu, collection times and settings, plus `now` as the server last told it. */
export const useShop = () => useContext(ShopContext)

/** Starts from what the server put in the page, then refreshes each minute and when the tab is looked at again. */
export function ShopProvider({ initial, children }) {
  const [shop, setShop] = useState(initial)
  const refresh = useCallback(async () => {
    try {
      const latest = await api('/shop')
      setShop((s) => ({ ...s, ...latest }))
    } catch {
      // Keep showing what we have; the server checks everything again when an order is placed.
    }
  }, [])
  useEffect(() => {
    const timer = setInterval(() => document.visibilityState === 'visible' && refresh(), 60_000)
    const onShow = () => document.visibilityState === 'visible' && refresh()
    document.addEventListener('visibilitychange', onShow)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onShow)
    }
  }, [refresh])
  const value = useMemo(() => ({ ...shop, now: new Date(shop.now), refresh }), [shop, refresh])
  return <ShopContext value={value}>{children}</ShopContext>
}
