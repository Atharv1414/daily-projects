import { useState } from 'react'
import { CAFE } from '../lib/cafe.js'
import { money } from '../lib/money.js'
import { getLastOrder } from '../lib/store.js'

export default function Order() {
  const order = getLastOrder()
  const [copied, setCopied] = useState('')
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(order.message)
      setCopied('Copied. Now open WhatsApp and paste it into your chat with Saladoux.')
    } catch {
      setCopied('Could not copy automatically. Select the message and copy it.')
    }
  }
  if (!order) {
    return (
      <div className="page page--narrow order">
        <h1 tabIndex={-1}>Your pre-order message</h1>
        <p>There is no order to send yet. <a href="#/build">Build a bowl</a> to start one.</p>
      </div>
    )
  }
  return (
    <div className="page page--narrow order">
      <p className="order__tick" aria-hidden="true">✓</p>
      <h1 tabIndex={-1}>Nearly there, {order.name.split(' ')[0]}</h1>
      <p className="lede">Saladoux takes pre-orders on WhatsApp. Send this message to confirm your order ({money(order.total)}, paid when you collect).</p>
      <label className="field order__message" htmlFor="message">
        <span>Your message</span>
        <textarea id="message" readOnly rows={Math.min(14, order.message.split('\n').length + 1)} value={order.message} onFocus={(e) => e.target.select()} />
      </label>
      <p className="button-row">
        <button type="button" className="button" onClick={copy}>Copy message</button>
        <a className="button button--primary" href={CAFE.whatsapp}>Open WhatsApp</a>
      </p>
      <p role="status" className="added">{copied}</p>
      <p className="muted">Your order is not confirmed until Saladoux replies. This unofficial concept website does not send anything itself, and its WhatsApp link is a placeholder.</p>
    </div>
  )
}
