import { pounds } from '../lib/format.js'
import { SIZES, SPEEDS } from '../lib/pricing.js'

/** The price breakdown, styled like a courier's docket. */
export default function PriceTicket({ price, size, speed, climb }) {
  if (!price) return null
  const lines = [
    ['Collection', price.base_pence],
    ['Distance', price.distance_pence],
    [`Climbing, ${climb} m at 6p a metre`, price.climb_pence],
    [SIZES[size].label, price.size_pence],
    ['Extra weight', price.weight_pence],
    [SPEEDS[speed].label, price.speed_pence],
  ].filter(([, pence], i) => i < 3 || pence > 0)
  return (
    <section className="ticket" aria-labelledby="ticket-title">
      <h2 id="ticket-title" className="ticket__title">
        Your price
      </h2>
      <dl className="ticket__lines">
        {lines.map(([label, pence]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{pounds(pence)}</dd>
          </div>
        ))}
        <div className="ticket__sub">
          <dt>Before VAT</dt>
          <dd>{pounds(price.subtotal_pence)}</dd>
        </div>
        <div>
          <dt>VAT at 20%</dt>
          <dd>{pounds(price.vat_pence)}</dd>
        </div>
      </dl>
      <p className="ticket__total" aria-live="polite">
        <span>Total</span> <strong>{pounds(price.total_pence)}</strong>
      </p>
      <p className="ticket__note">
        {pounds(price.rider_pay_pence)} of this goes to the rider. Riding it instead of driving saves about{' '}
        {price.co2e_saved_g < 1000 ? `${price.co2e_saved_g} g` : `${(price.co2e_saved_g / 1000).toFixed(1)} kg`} of CO₂e.
      </p>
    </section>
  )
}
