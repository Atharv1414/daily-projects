import { useId, useMemo, useState } from 'react'
import CostLadder from '../components/CostLadder.jsx'
import { LEGAL_MAX_MONTHLY, LIMITS, RATE_BANDS, affordability, aprFromMonthly, compare, quote } from '../lib/loans.js'
import { clamp, parsePounds, percent, pounds, poundsRounded } from '../lib/money.js'
import { replaceQuery } from '../lib/router.js'

const TERMS = [3, 6, 9, 12, 18, 24, 36, 48, 60]

/** Reads ?amount=&months= defensively: anything odd falls back to a sensible loan. */
export function readLoanQuery(query) {
  const amount = Number(query.amount)
  const months = Number(query.months)
  return {
    amount: Number.isFinite(amount) && amount > 0 ? clamp(Math.round(amount), LIMITS.minAmount, LIMITS.maxAmount) : 500,
    months: Number.isInteger(months) ? clamp(months, LIMITS.minMonths, LIMITS.maxMonths) : 6,
  }
}

export default function Borrow({ query }) {
  const initial = readLoanQuery(query)
  const [amount, setAmount] = useState(initial.amount)
  const [amountText, setAmountText] = useState(String(initial.amount))
  const [months, setMonths] = useState(initial.months)
  const [income, setIncome] = useState('')
  const [outgoings, setOutgoings] = useState('')
  const ids = { amount: useId(), months: useId(), amountError: useId(), income: useId(), outgoings: useId() }

  const typed = parsePounds(amountText)
  const amountError = amountText !== String(amount) && !(typed >= LIMITS.minAmount && typed <= LIMITS.maxAmount)
    ? `Enter an amount from £${LIMITS.minAmount} to £${LIMITS.maxAmount.toLocaleString('en-GB')}, in whole pounds.`
    : null

  const q = useMemo(() => quote(amount, months), [amount, months])
  const ladder = useMemo(() => compare(amount, months), [amount, months])

  const update = (nextAmount, nextMonths) => {
    setAmount(nextAmount)
    setMonths(nextMonths)
    replaceQuery('/borrow', { amount: nextAmount, months: nextMonths })
  }

  const onAmountText = (text) => {
    setAmountText(text)
    const value = parsePounds(text)
    if (value >= LIMITS.minAmount && value <= LIMITS.maxAmount) update(Math.round(value), months)
  }

  const afford = income !== '' && outgoings !== '' && q.ok
    ? affordability(q.monthlyPayment, parsePounds(income), parsePounds(outgoings))
    : null

  return (
    <div className="page page--borrow">
      <header className="page__head">
        <p className="kicker">Loans from £100 to £15,000</p>
        <h1>See exactly what a loan costs, before you ask for one.</h1>
        <p className="lede">No fees, no penalty for paying early, and interest only on what you still owe. Move the sliders and compare us with the other places people borrow from.</p>
      </header>

      <section className="calculator" aria-labelledby="calc-title">
        <h2 id="calc-title" className="visually-hidden">Loan calculator</h2>
        <div className="calculator__controls">
          <div className="field">
            <label htmlFor={ids.amount}>How much?</label>
            <div className="field__money">
              <span aria-hidden="true">£</span>
              <input id={ids.amount} inputMode="numeric" value={amountText} onChange={(e) => onAmountText(e.target.value)}
                aria-invalid={amountError ? 'true' : undefined} aria-describedby={amountError ? ids.amountError : undefined} />
            </div>
            <input type="range" min={LIMITS.minAmount} max={LIMITS.maxAmount} step={amount < 2000 ? 50 : 250} value={amount}
              aria-label="Loan amount" aria-valuetext={poundsRounded(amount * 100)}
              onChange={(e) => { const v = Number(e.target.value); setAmountText(String(v)); update(v, months) }} />
            {amountError && <p className="field__error" id={ids.amountError}>{amountError}</p>}
          </div>
          <div className="field">
            <label htmlFor={ids.months}>Over how long?</label>
            <select id={ids.months} value={months} onChange={(e) => update(amount, Number(e.target.value))}>
              {TERMS.map((t) => <option key={t} value={t}>{t} months{t >= 12 && t % 12 === 0 ? ` (${t / 12} year${t > 12 ? 's' : ''})` : ''}</option>)}
            </select>
          </div>
        </div>

        {q.ok && (
          <dl className="quote" aria-live="polite">
            <div className="quote__main">
              <dt>Each month</dt>
              <dd>{pounds(q.monthlyPayment)}</dd>
            </div>
            <div><dt>Total to repay</dt><dd>{pounds(q.totalRepaid)}</dd></div>
            <div><dt>Interest</dt><dd>{pounds(q.totalInterest)}</dd></div>
            <div><dt>Rate</dt><dd>{percent(q.band.monthlyRate, 2)} a month · {percent(q.apr)} APR</dd></div>
          </dl>
        )}
        <p className="small">Representative example: borrow £1,000 over 12 months at 2% a month on the reducing balance (26.8% APR). Repay 11 payments of £94.56 and a final payment of £94.54; total £1,134.70.</p>
      </section>

      <CostLadder rows={ladder} amount={amount} months={months} />
      {ladder[0]?.id !== 'union' && (
        <p className="honest" role="note">
          <strong>We are not the cheapest here, and we will say so.</strong> If you already have a credit card at {ladder[0]?.note.split(",")[0]} and you are sure you will clear it in {months} months, it costs less. Our loans suit people who want a fixed payment, have been turned down elsewhere, or want to build up savings at the same time.
        </p>
      )}

      <section className="afford" aria-labelledby="afford-title">
        <h2 id="afford-title">Could it fit your budget?</h2>
        <p>Optional, and it stays on your screen. A rough check, not a decision: we always talk it through with you.</p>
        <div className="afford__fields">
          <div className="field">
            <label htmlFor={ids.income}>Money in each month</label>
            <div className="field__money"><span aria-hidden="true">£</span><input id={ids.income} inputMode="decimal" value={income} onChange={(e) => setIncome(e.target.value)} /></div>
          </div>
          <div className="field">
            <label htmlFor={ids.outgoings}>Bills and essentials each month</label>
            <div className="field__money"><span aria-hidden="true">£</span><input id={ids.outgoings} inputMode="decimal" value={outgoings} onChange={(e) => setOutgoings(e.target.value)} /></div>
          </div>
        </div>
        {afford && (
          <p className={`afford__result afford__result--${afford.level}`} role="status">
            {afford.level === 'comfortable' && `With ${pounds(afford.spare)} spare a month, a payment of ${pounds(q.monthlyPayment)} looks manageable.`}
            {afford.level === 'tight' && `It would take a large part of your ${pounds(afford.spare)} spare each month. A longer term would lower the payment.`}
            {afford.level === 'stretched' && 'This looks stretched. Pop in or call us first: we can often find a smaller or longer loan, or help with the budget itself.'}
            {afford.level === 'unknown' && 'Enter both amounts in pounds to see a rough check.'}
          </p>
        )}
      </section>

      {q.ok && (
        <details className="schedule">
          <summary>Month-by-month repayments ({q.months} payments)</summary>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Repayment schedule">
            <table>
              <thead><tr><th scope="col">Month</th><th scope="col">Payment</th><th scope="col">Interest</th><th scope="col">Off the loan</th><th scope="col">Still owed</th></tr></thead>
              <tbody>
                {q.rows.map((r) => (
                  <tr key={r.month}><td>{r.month}</td><td>{pounds(r.payment)}</td><td>{pounds(r.interest)}</td><td>{pounds(r.principal)}</td><td>{pounds(r.balance)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}

      <section className="bands" aria-labelledby="bands-title">
        <h2 id="bands-title">Our rates</h2>
        <ul className="bands__list">
          {RATE_BANDS.map((b) => (
            <li key={b.from} className={q.ok && q.band === b ? 'is-current' : undefined}>
              <span className="bands__range">£{b.from.toLocaleString('en-GB')} to £{b.to.toLocaleString('en-GB')}</span>
              <span className="bands__rate">{percent(b.monthlyRate, 2)} a month</span>
              <span className="bands__apr">{percent(aprFromMonthly(b.monthlyRate))} APR</span>
            </li>
          ))}
        </ul>
        <p className="small">By law a credit union can charge at most {percent(LEGAL_MAX_MONTHLY, 0)} a month ({percent(aprFromMonthly(LEGAL_MAX_MONTHLY))} APR). We stay well under it.</p>
        <p><a className="button" href="#/join">Become a member to apply</a></p>
      </section>
    </div>
  )
}
