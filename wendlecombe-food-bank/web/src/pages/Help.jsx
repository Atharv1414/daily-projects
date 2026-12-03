import { useState } from 'react'
import { Page } from '../components/Layout.jsx'
import { CATEGORY_ORDER, parcelTemplate, totalItems } from '../lib/parcel.js'

const LABELS = {
  tinned_protein: 'Tinned meat or fish',
  tinned_veg: 'Tinned vegetables and beans',
  tinned_fruit: 'Tinned fruit or pudding',
  pasta_rice: 'Pasta, rice or noodles',
  cereal: 'Breakfast cereal',
  soup: 'Soup',
  sauces: 'Pasta or curry sauce',
  tea_coffee: 'Tea or coffee',
  uht_milk: 'Long-life milk',
  toiletries: 'Toiletries',
}

const HOURS = [
  ['Monday', '10:00 to 13:00'],
  ['Wednesday', '10:00 to 13:00'],
  ['Friday', '10:00 to 13:00'],
  ['Saturday', '10:00 to 12:00'],
]

const FAQ = [
  [
    'Who can give me a voucher?',
    'Your GP surgery or health visitor, your child’s school, Citizens Advice, the council’s housing team, the Jobcentre and several local charities. They send us a code; you just bring it (on paper or your phone).',
  ],
  [
    'How many times can I come?',
    'There is no fixed limit. After three parcels in six months a coordinator will sit down with you and your referrer to look at what longer-term help might work, such as a benefits check or help with debts.',
  ],
  [
    'I do not eat pork / I am vegetarian / I have coeliac disease.',
    'Tell the person who refers you, or tell us on the day. We swap items to suit you, and if we run short of something we say so rather than leave you guessing.',
  ],
  [
    'I have no cooker or my gas is off.',
    'We pack food that does not need cooking or only needs a kettle, and can give you a pre-paid energy top-up voucher if your referrer asks for one.',
  ],
]

function Stepper({ id, label, value, min, max, onChange }) {
  return (
    <div className="stepper">
      <label htmlFor={id}>{label}</label>
      <div className="stepper__controls">
        <button type="button" onClick={() => onChange(value - 1)} disabled={value <= min} aria-label={`Fewer ${label.toLowerCase()}`}>
          −
        </button>
        <input
          id={id}
          type="number"
          inputMode="numeric"
          min={min}
          max={max}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
        />
        <button type="button" onClick={() => onChange(value + 1)} disabled={value >= max} aria-label={`More ${label.toLowerCase()}`}>
          +
        </button>
      </div>
    </div>
  )
}

function ParcelCalculator() {
  const [adults, setAdults] = useState(1)
  const [children, setChildren] = useState(2)
  const clamp = (v, lo, hi) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, Math.round(v))) : lo)
  const a = clamp(adults, 1, 10)
  const c = clamp(children, 0, Math.min(10, 12 - a))
  const template = parcelTemplate(a, c)
  return (
    <section className="calculator panel" aria-labelledby="calc-heading">
      <h2 id="calc-heading">What is in a parcel?</h2>
      <p>Each parcel has three days of meals. Change the household to see how it scales.</p>
      <div className="calculator__inputs">
        <Stepper id="adults" label="Adults" value={a} min={1} max={10} onChange={(v) => setAdults(clamp(v, 1, 10))} />
        <Stepper id="children" label="Children" value={c} min={0} max={Math.min(10, 12 - a)} onChange={(v) => setChildren(clamp(v, 0, 10))} />
      </div>
      <table className="calculator__table">
        <caption className="visually-hidden">Parcel contents for {a} adults and {c} children</caption>
        <tbody>
          {CATEGORY_ORDER.map((key) => (
            <tr key={key}>
              <th scope="row">{LABELS[key]}</th>
              <td>{template[key]}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Items in total</th>
            <td>{totalItems(template)}</td>
          </tr>
        </tfoot>
      </table>
    </section>
  )
}

export default function Help() {
  return (
    <Page
      title="Get help"
      kicker="Food for three days, no questions about why"
      lede="If you cannot afford food right now, you are not alone and you do not need to explain why."
    >
      <ol className="steps">
        <li>
          <h2>Ask for a voucher</h2>
          <p>Speak to anyone who supports you. They check a few details and send us a voucher code.</p>
        </li>
        <li>
          <h2>Come to Mill Lane</h2>
          <p>Bring the code within 14 days. A volunteer will offer you a hot drink while your parcel is packed.</p>
        </li>
        <li>
          <h2>Take home three days of food</h2>
          <p>Packed to suit your household and diet. We can help carry it, or deliver if you cannot get here.</p>
        </li>
      </ol>
      <div className="columns columns--wide-left">
        <ParcelCalculator />
        <div>
          <section aria-labelledby="hours-heading">
            <h2 id="hours-heading">Opening times</h2>
            <table className="hours">
              <tbody>
                {HOURS.map(([day, time]) => (
                  <tr key={day}>
                    <th scope="row">{day}</th>
                    <td>{time}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section aria-labelledby="faq-heading">
            <h2 id="faq-heading">Questions people ask</h2>
            {FAQ.map(([q, a]) => (
              <details key={q} className="faq">
                <summary>{q}</summary>
                <p>{a}</p>
              </details>
            ))}
          </section>
        </div>
      </div>
    </Page>
  )
}
