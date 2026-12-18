import { useRef, useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import { Check, ErrorSummary, Field } from '../components/Field.jsx'
import { replaceQuery } from '../lib/router.js'
import { OFFER, amountError, gbp, parseAmount, projection, validateInterest } from '../lib/shares.js'

const LABELS = { name: 'int-name', email: 'int-email', postcode: 'int-postcode', amount: 'int-amount', adult: 'int-adult', risk: 'int-risk' }

export default function Shares({ query }) {
  const [amountText, setAmountText] = useState(query.amount ?? '1000')
  const amountProblem = amountError(amountText)
  const amount = amountProblem ? null : parseAmount(amountText)
  const plan = amount ? projection(amount) : null

  const onAmount = (value) => {
    setAmountText(value)
    if (!amountError(value)) replaceQuery('/shares', { amount: parseAmount(value) })
  }

  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Share offer 2027 · closes 28 February 2027</p>
        <h1>Own a piece of the river’s second screw</h1>
        <p className="lead">
          We are raising {gbp(OFFER.raising)} in community shares to build a 15 kW screw for summer flows beside
          the existing one. Members get a say, a target return, and their money back over time. The town gets
          more of its own power and a bigger fund.
        </p>
      </header>

      <section className="terms" aria-labelledby="terms-title">
        <h2 id="terms-title" className="section-title">The terms in plain English</h2>
        <dl className="terms__list">
          <div><dt>Holdings</dt><dd>From {gbp(OFFER.min)} to {gbp(OFFER.max)} per member, in whole pounds.</dd></div>
          <div><dt>Return</dt><dd>A target of {Math.round(OFFER.targetRate * 100)}% a year on the capital you still hold, from year {OFFER.firstInterestYear}. A target, not a promise: it depends on rain.</dd></div>
          <div><dt>Getting your money back</dt><dd>Repaid in equal parts each year from year {OFFER.repayFrom} to year {OFFER.repayTo}. Shares cannot be sold to anyone else.</dd></div>
          <div><dt>Say</dt><dd>One member, one vote at the AGM, whether you hold £100 or £20,000.</dd></div>
        </dl>
      </section>

      <section className="calculator" aria-labelledby="calc-title">
        <div className="calculator__input">
          <h2 id="calc-title" className="section-title">What a holding would do</h2>
          <Field id="calc-amount" label="Amount to invest" hint={`£${OFFER.min} to £${OFFER.max.toLocaleString('en-GB')}`} error={amountProblem}>
            {(props) => (
              <div className="money">
                <span aria-hidden="true">£</span>
                <input {...props} inputMode="numeric" autoComplete="off" value={amountText} onChange={(e) => onAmount(e.target.value)} />
              </div>
            )}
          </Field>
          <div className="presets" role="group" aria-label="Common amounts">
            {[250, 1000, 5000, 20000].map((n) => (
              <button key={n} type="button" className="button button--small" aria-pressed={amount === n} onClick={() => onAmount(String(n))}>{gbp(n)}</button>
            ))}
          </div>
        </div>
        {plan ? (
          <div className="calculator__result" aria-live="polite">
            <dl className="totals">
              <div><dt>Interest at the target rate over {OFFER.repayTo} years</dt><dd><CountUp to={Math.round(plan.interest)} prefix="£" /></dd></div>
              <div><dt>Capital returned</dt><dd><CountUp to={Math.round(plan.capital)} prefix="£" /></dd></div>
              <div><dt>Back to you in total</dt><dd><CountUp to={Math.round(plan.total)} prefix="£" /></dd></div>
            </dl>
            <div className="table-wrap" tabIndex={0} role="region" aria-label="Year by year">
              <table className="schedule">
                <caption>Year by year, at the {Math.round(OFFER.targetRate * 100)}% target</caption>
                <thead><tr><th scope="col">Year</th><th scope="col">Held at start</th><th scope="col">Interest</th><th scope="col">Capital back</th></tr></thead>
                <tbody>
                  {plan.rows.map((r) => (
                    <tr key={r.year}>
                      <th scope="row">{r.year}</th>
                      <td>{gbp(r.opening, 2)}</td>
                      <td>{r.interest ? gbp(r.interest, 2) : '—'}</td>
                      <td>{r.capital ? gbp(r.capital, 2) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <p className="calculator__empty">Enter an amount between {gbp(OFFER.min)} and {gbp(OFFER.max)} to see the year-by-year figures.</p>
        )}
      </section>

      <aside className="risk" aria-labelledby="risk-title">
        <h2 id="risk-title">Your capital is at risk</h2>
        <p>
          Community shares are not a savings account. They are not covered by the Financial Services
          Compensation Scheme, and you could get back less than you put in. In a dry run of years the society
          might pay no interest at all, and the board can delay repayments to protect the scheme.
        </p>
      </aside>

      <InterestForm defaultAmount={amount ? String(amount) : ''} />
    </>
  )
}

function InterestForm({ defaultAmount }) {
  const [form, setForm] = useState({ name: '', email: '', postcode: '', amount: defaultAmount, adult: false, risk: false })
  const [errors, setErrors] = useState({})
  const [sent, setSent] = useState(null)
  const summary = useRef(null)
  const set = (field) => (value) => setForm((f) => ({ ...f, [field]: value }))

  const submit = (e) => {
    e.preventDefault()
    const found = validateInterest(form)
    setErrors(found)
    if (Object.keys(found).length > 0) {
      requestAnimationFrame(() => summary.current?.focus())
      return
    }
    setSent({ name: form.name.trim(), amount: parseAmount(form.amount) })
  }

  if (sent) {
    return (
      <section className="confirm" aria-labelledby="confirm-title">
        <h2 id="confirm-title" tabIndex={-1} ref={(el) => el?.focus()}>Thank you, {sent.name}</h2>
        <p>We have noted an interest of {gbp(sent.amount)}. In the real offer you would now get the full offer document and an application form by email.</p>
        <p className="confirm__note">This is a demonstration site: nothing has been sent or stored.</p>
      </section>
    )
  }

  return (
    <section className="interest" aria-labelledby="interest-title">
      <h2 id="interest-title" className="section-title">Register your interest</h2>
      <p>We will send you the offer document. This is not an application and commits you to nothing.</p>
      <form noValidate onSubmit={submit}>
        <ErrorSummary errors={errors} labels={LABELS} summaryRef={summary} />
        <div className="form-grid">
          <Field id="int-name" label="Full name" error={errors.name}>
            {(p) => <input {...p} autoComplete="name" value={form.name} onChange={(e) => set('name')(e.target.value)} />}
          </Field>
          <Field id="int-email" label="Email" error={errors.email}>
            {(p) => <input {...p} type="email" autoComplete="email" value={form.email} onChange={(e) => set('email')(e.target.value)} />}
          </Field>
          <Field id="int-postcode" label="Postcode" hint="Members within 10 miles get priority if the offer is oversubscribed." error={errors.postcode}>
            {(p) => <input {...p} autoComplete="postal-code" value={form.postcode} onChange={(e) => set('postcode')(e.target.value)} />}
          </Field>
          <Field id="int-amount" label="Amount you are thinking of" hint="In pounds" error={errors.amount}>
            {(p) => <input {...p} inputMode="numeric" value={form.amount} onChange={(e) => set('amount')(e.target.value)} />}
          </Field>
        </div>
        <Check id="int-adult" label="I am 16 or over" checked={form.adult} onChange={set('adult')} error={errors.adult} />
        <Check id="int-risk" label="I understand my capital is at risk and not covered by the FSCS" checked={form.risk} onChange={set('risk')} error={errors.risk} />
        <button type="submit" className="button button--primary">Register interest</button>
      </form>
    </section>
  )
}
