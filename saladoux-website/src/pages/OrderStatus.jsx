import { useEffect } from 'react'
import { Bowl } from '../art/Dishes.jsx'
import { finishPaying } from '../basket.js'
import { forgetContact } from '../contact.js'
import { tel } from '../components/Layout.jsx'
import { Allergens } from '../components/Diet.jsx'
import { CAFE } from '../lib/cafe.js'
import { inSentence, londonParts } from '../lib/hours.js'
import { money } from '../lib/money.js'
import { sayTime } from '../lib/slots.js'
import { Link } from '../router.jsx'
import { useShop } from '../shop.jsx'
import { useLiveOrder } from '../useLiveOrder.js'

const STEPS = [['paid', 'Order received'], ['preparing', 'Being made'], ['ready', 'Ready to collect'], ['collected', 'Collected']]
const HEADLINE = {
  pending: () => 'Checking your payment',
  paid: (o, when) => `Thanks${o.name ? `, ${o.name.split(' ')[0]}` : ''}. See you ${when}`,
  preparing: () => 'We’re making it now',
  ready: () => 'It’s ready. Come and get it',
  collected: () => 'Enjoy your lunch',
  cancelled: () => 'This order was cancelled',
  expired: () => 'This order wasn’t paid for',
}

export default function OrderStatus({ token }) {
  const { now, live, cafe } = useShop()
  const { order, error } = useLiveOrder(token)
  const paid = order && !['pending', 'expired'].includes(order.status)
  useEffect(() => {
    if (!paid) return
    finishPaying(token)
    forgetContact()
  }, [paid, token])

  if (!order) return <div className="wrap page page--narrow"><h1 tabIndex={-1}>{error || 'Finding your order…'}</h1></div>
  const when = `${inSentence(order.date, londonParts(now).date)} at ${sayTime(order.time)}`
  const at = STEPS.findIndex(([s]) => s === order.status)
  const phone = <a href={tel(cafe.phone)}>{cafe.phone}</a>
  return (
    <div className="wrap page status">
      <div>
        {order.number ? <p className="status__number">Order {order.number}</p> : null}
        <h1 tabIndex={-1} aria-live="polite">{HEADLINE[order.status](order, when)}</h1>
        {at >= 0 ? (
          <ol className="steps">
            {STEPS.map(([s, label], i) => <li key={s} className={i <= at ? 'steps__done' : undefined} aria-current={i === at ? 'step' : undefined}>{label}</li>)}
          </ol>
        ) : null}
        {order.status === 'pending' ? <p>This usually takes a few seconds. The page updates by itself.</p> : null}
        {order.refunded ? <p>We’ve refunded {money(order.total)} to your card. It can take a few days to show.</p> : null}
        {order.status === 'expired' ? <><p>{order.refunded ? 'Your' : 'Nothing was charged, and your'} collection time has been released.</p><p className="actions"><Link className="button" to="/checkout">Go back to your order</Link></p></> : null}
        {order.status === 'cancelled' ? <p>{order.refunded ? <>Call us on {phone} if you weren’t expecting this.</> : <>Your bank turned down the refund. Call us on {phone} and we’ll pay you back another way.</>}</p> : null}
        {['paid', 'preparing', 'ready'].includes(order.status) ? <p>Collect {when} from {CAFE.street}. Give your name{order.number ? ` or order number ${order.number}` : ''}. This page updates by itself.</p> : null}
        {!live && order.number ? <p>On the real site you’d also get this by email. <a href={`/api/orders/${token}/email`}>See the email</a></p> : null}
        {live && at >= 0 && at < 3 ? <p>We’ve sent a copy to your email address, with a link back to this page.</p> : null}
        {['paid', 'preparing'].includes(order.status) ? <p className="small">Need to change something? Call us on {phone}.</p> : null}
      </div>
      <section className="summary" aria-labelledby="ordered">
        <h2 id="ordered" className="summary__title">What you ordered</h2>
        <ul className="lines lines--plain">
          {order.lines.map((l, i) => (
            <li key={i} className="line">
              {l.bowl ? <Bowl className="line__bowl" salads={l.bowl.salads} size={l.bowl.salads.length} toppings={l.bowl.toppings} /> : null}
              <div className="line__body"><h3>{l.qty > 1 ? `${l.qty} × ` : ''}{l.name}</h3>{l.salads.length ? <p className="small">{[...l.salads, ...l.toppings].join(', ')}</p> : null}<Allergens list={l.allergens} /></div>
              <p className="line__total">{money(l.total)}</p>
            </li>
          ))}
        </ul>
        {order.notes ? <p><b>Your note:</b> {order.notes}</p> : null}
        <dl className="prices"><div className="prices__total"><dt>{paid ? 'Paid' : 'Total'}</dt><dd>{money(order.total)}</dd></div></dl>
      </section>
    </div>
  )
}
