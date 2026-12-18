import { useMemo, useState } from 'react'
import { PLAN_LENGTHS, PLANS } from '../lib/cafe.js'
import { londonParts } from '../lib/hours.js'
import { money } from '../lib/money.js'
import { LEAD_DAYS, planById, planPrice, schedule, validatePlan, WEEKDAYS } from '../lib/plans.js'
import { dispatch } from '../lib/store.js'

export function shortDate(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'UTC' })
}

export default function Plans() {
  const [plan, setPlan] = useState('five')
  const [weeks, setWeeks] = useState(4)
  const [days, setDays] = useState([2, 3, 4, 5, 6])
  const [skipped, setSkipped] = useState([])
  const [errors, setErrors] = useState([])
  const [added, setAdded] = useState(false)
  const p = planById(plan)
  const price = planPrice(plan, weeks)
  const today = londonParts(new Date()).date
  const dates = useMemo(() => (days.length === p.lunches ? schedule(today, days, weeks, skipped) : []), [today, days, weeks, skipped, p.lunches])

  const choosePlan = (id) => {
    setPlan(id)
    const n = planById(id).lunches
    setDays((d) => (d.length > n ? d.slice(0, n) : n === 5 ? [2, 3, 4, 5, 6] : d))
    setAdded(false)
    setErrors([])
  }
  const toggleDay = (d) => {
    setDays((list) => (list.includes(d) ? list.filter((x) => x !== d) : list.length < p.lunches ? [...list, d].sort() : list))
    setAdded(false)
  }
  const add = () => {
    const problems = validatePlan({ plan, days })
    setErrors(problems)
    if (problems.length) return
    dispatch({ type: 'setPlan', plan, weeks, days, dates: dates.map((d) => d.date) })
    setAdded(true)
  }

  return (
    <div className="page">
      <header className="page__head">
        <h1 tabIndex={-1}>Lunch plans</h1>
        <p className="notice">A proposal for Saladoux: plans and prices are samples, not something the café offers yet.</p>
        <p>For people who work nearby. Choose your days, and a bowl of your choice is ready to collect each lunchtime. Pick your salads at the counter on the day, or send your choice on WhatsApp by 10am.</p>
      </header>
      <div className="builder">
        <div className="builder__steps">
          <fieldset className="card">
            <legend>Plan</legend>
            <div className="radio-cards radio-cards--row">
              {PLANS.map((x) => (
                <label key={x.id} className="radio-card">
                  <input type="radio" name="plan" value={x.id} checked={plan === x.id} onChange={() => choosePlan(x.id)} />
                  <span className="radio-card__title">{x.name}</span>
                  <span className="radio-card__meta">{money(x.perLunch)} a lunch, any regular bowl</span>
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="card">
            <legend>How long</legend>
            <div className="radio-cards radio-cards--row">
              {PLAN_LENGTHS.map((l) => (
                <label key={l.weeks} className="radio-card radio-card--small">
                  <input type="radio" name="weeks" value={l.weeks} checked={weeks === l.weeks} onChange={() => { setWeeks(l.weeks); setSkipped([]); setAdded(false) }} />
                  <span className="radio-card__title">{l.weeks} weeks</span>
                  <span className="radio-card__meta">{l.discount ? `${Math.round(l.discount * 100)}% off` : 'Try it out'}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <fieldset className="card" aria-describedby="days-help">
            <legend>Which days?</legend>
            <p id="days-help" className="muted">Choose {p.lunches}. {days.length} chosen.</p>
            <div className="day-picks">
              {WEEKDAYS.map(([d, label]) => (
                <label key={d} className="chip">
                  <input type="checkbox" checked={days.includes(d)} disabled={!days.includes(d) && days.length >= p.lunches} onChange={() => toggleDay(d)} />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </fieldset>
          {dates.length ? (
            <fieldset className="card">
              <legend>Away for a week?</legend>
              <p className="muted">Skip it and the lunches are added on at the end, so you never lose one you paid for.</p>
              <div className="day-picks">
                {Array.from({ length: weeks }, (_, i) => i + 1).map((w) => (
                  <label key={w} className="chip">
                    <input type="checkbox" checked={skipped.includes(w)} onChange={() => setSkipped((s) => (s.includes(w) ? s.filter((x) => x !== w) : [...s, w]))} />
                    <span>Skip week {w}</span>
                  </label>
                ))}
              </div>
            </fieldset>
          ) : null}
        </div>
        <aside className="card builder__summary" aria-labelledby="plan-summary">
          <h2 id="plan-summary">Your plan</h2>
          <dl className="summary__rows">
            <div><dt>{price.lunches} lunches</dt><dd>{money(price.full)}</dd></div>
            {price.saving ? <div><dt>{weeks}-week saving</dt><dd>−{money(price.saving)}</dd></div> : null}
            <div className="summary__total"><dt>Total</dt><dd>{money(price.total)}</dd></div>
          </dl>
          <p className="muted">That is {money(price.perLunch)} a lunch. Orders close {LEAD_DAYS} days before your first lunch.</p>
          {errors.length ? <p className="field-error" role="alert">{errors[0]}</p> : null}
          {dates.length ? (
            <>
              <h3>Your lunches</h3>
              <ol className="lunch-dates">
                {dates.map((d) => <li key={d.date}>{shortDate(d.date)}</li>)}
              </ol>
            </>
          ) : (
            <p>Choose {p.lunches} days to see your dates.</p>
          )}
          <button type="button" className="button button--primary button--wide" onClick={add}>Add plan to order</button>
          <p role="status" className="added">{added ? <>Plan added. <a href="#/basket">View your order</a></> : null}</p>
        </aside>
      </div>
    </div>
  )
}
