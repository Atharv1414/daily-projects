import { useEffect, useState } from 'react'
import { api } from './api.js'
import { useShop } from './shop.jsx'

const SETTLED = ['collected', 'cancelled', 'expired']

/** An order that keeps itself up to date: often while a payment is being confirmed, then every 10 seconds. */
export function useLiveOrder(token) {
  const { order: first } = useShop()
  const [order, setOrder] = useState(first?.token === token ? first : null)
  const [error, setError] = useState('')
  const status = order?.status
  useEffect(() => {
    if (SETTLED.includes(status)) return undefined
    let timer
    let stopped = false
    const load = async () => {
      clearTimeout(timer)
      if (document.visibilityState === 'hidden') return // picked up again when the page is looked at
      try {
        const latest = await api(`/orders/${encodeURIComponent(token)}`)
        if (stopped) return
        setOrder(latest)
        setError('')
      } catch (e) {
        if (stopped) return
        setError(e.message)
        if (e.status === 404) return
      }
      timer = setTimeout(load, status === 'pending' ? 3000 : 10_000)
    }
    timer = setTimeout(load, status ? 3000 : 0)
    document.addEventListener('visibilitychange', load)
    return () => {
      stopped = true
      clearTimeout(timer)
      document.removeEventListener('visibilitychange', load)
    }
  }, [token, status])
  return { order, error }
}
