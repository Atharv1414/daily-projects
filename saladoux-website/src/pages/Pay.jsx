import { useState } from 'react'
import { api } from '../api.js'
import { inSentence, londonParts } from '../lib/hours.js'
import { money } from '../lib/money.js'
import { sayTime } from '../lib/slots.js'
import { useRouter } from '../router.jsx'
import { useShop } from '../shop.jsx'
import { useLiveOrder } from '../useLiveOrder.js'

/** Stands in for Stripe's page when there is no Stripe key, so the whole journey can be shown. Asks for no card details. */
export default function Pay({ token }) {
  const { go } = useRouter()
  const { now } = useShop()
  const { order, error: loadError } = useLiveOrder(token)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const pay = async () => {
    setBusy(true)
    try {
      await api(`/orders/${token}/demo-payment`, { method: 'POST' })
      go(`/order/${token}`, { replace: true })
    } catch (e) {
      setBusy(false)
      setError(e.message)
    }
  }
  const back = () => go(`/checkout?back=${token}`, { replace: true })
  return (
    <div className="wrap page page--narrow pay">
      <p className="pay__label">Demo payment page</p>
      <h1 tabIndex={-1}>{order ? `Pay ${money(order.total)}` : 'One moment…'}</h1>
      <p>On the real site this is Stripe’s secure card page. Here nothing is charged, and there’s no card to enter.</p>
      {order ? <p>Collecting <b>{inSentence(order.date, londonParts(now).date)} at {sayTime(order.time)}</b>. We’re holding that time for 12 minutes.</p> : null}
      <p className="actions">
        <button type="button" className="button" onClick={pay} disabled={busy || !order}>Pretend to pay</button>
        <button type="button" className="button button--quiet" onClick={back}>Go back without paying</button>
      </p>
      <div role="alert">{error || loadError ? <p className="message message--bad">{error || loadError}</p> : null}</div>
    </div>
  )
}
