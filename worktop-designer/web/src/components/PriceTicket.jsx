import { hours, pounds } from '../lib/format.js'

export default function PriceTicket({ price, caption = 'Your price' }) {
  return (
    <section className="ticket" aria-label={caption}>
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col" className="num">
              Price
            </th>
          </tr>
        </thead>
        <tbody>
          {price.lines.map((line) => (
            <tr key={`${line.code}-${line.label}`}>
              <td>
                {line.label}
                {line.quantity > 1 && line.code !== 'edge' && line.code !== 'finish' && line.code !== 'fitting' ? ` × ${line.quantity}` : ''}
              </td>
              <td className="num">{pounds(line.pence)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">VAT at 20%</th>
            <td className="num">{pounds(price.vat_pence)}</td>
          </tr>
          <tr className="ticket__total">
            <th scope="row">Total</th>
            <td className="num" data-testid="total">
              {pounds(price.total_pence)}
            </td>
          </tr>
          <tr>
            <th scope="row">Deposit to book (30%)</th>
            <td className="num">{pounds(price.deposit_pence)}</td>
          </tr>
        </tfoot>
      </table>
      <p className="ticket__note">
        About {hours(price.workshop_hours_tenths)} of bench time · delivery zone {price.delivery_zone}
      </p>
    </section>
  )
}
