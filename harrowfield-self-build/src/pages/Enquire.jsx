import { useRef, useState } from 'react'
import { PLOTS, plotById } from '../data/plots.js'
import { STATUS_LABEL } from '../data/site.js'
import { designById } from '../data/designs.js'
import { formatGbp } from '../lib/costs.js'
import { BUDGETS, FINANCE, reference, validateEnquiry } from '../lib/enquiry.js'
import { useShortlist } from '../lib/shortlist.js'

const ORDER = ['name', 'email', 'phone', 'plots', 'budget', 'finance', 'message']

export default function Enquire({ query }) {
  const { ids: shortlist, toggle } = useShortlist()
  const open = PLOTS.filter((p) => p.status !== 'sold')
  const fromLink = plotById(query.plot)
  const design = designById(query.d)
  const [form, setForm] = useState(() => ({
    name: '', email: '', phone: '', budget: '', finance: '', register: false,
    plots: [...new Set([...(fromLink && fromLink.status !== 'sold' ? [fromLink.id] : []), ...shortlist.filter((id) => plotById(id)?.status !== 'sold')])],
    message: design && fromLink ? `Interested in a ${design.name}${query.b ? ` (${query.b} bed)` : ''} on plot ${fromLink.id}.` : '',
  }))
  const [errors, setErrors] = useState({})
  const [sent, setSent] = useState(null)
  const summary = useRef(null)
  const done = useRef(null)

  const set = (field) => (e) => {
    // Read the value now: React restores a controlled input before a deferred updater would run.
    const value = e.target.type === 'checkbox' ? e.target.checked : e.target.value
    setForm((f) => ({ ...f, [field]: value }))
  }
  const togglePlot = (id) => setForm((f) => ({ ...f, plots: f.plots.includes(id) ? f.plots.filter((x) => x !== id) : [...f.plots, id].sort((a, b) => a - b) }))

  const submit = (e) => {
    e.preventDefault()
    const found = validateEnquiry(form)
    setErrors(found)
    if (Object.keys(found).length) {
      requestAnimationFrame(() => summary.current?.focus())
      return
    }
    setSent({ ref: reference(form), ...form })
    requestAnimationFrame(() => done.current?.focus())
  }

  if (sent) {
    return (
      <section className="page narrow">
        <h1 ref={done} tabIndex={-1}>Thank you, {sent.name.split(' ')[0]}</h1>
        <p className="lede">Your enquiry reference is <strong className="mono">{sent.ref}</strong>.</p>
        <p>In a real scheme the trust's plot officer would now call you about plot{sent.plots.length > 1 ? 's' : ''} {sent.plots.join(', ')}. This is a demonstration site, so <strong>nothing was sent</strong> and nothing was stored.</p>
        <p><a className="button button--quiet" href="#/plots">Back to the plots</a></p>
      </section>
    )
  }

  const errorIds = ORDER.filter((k) => errors[k])
  const describe = (k) => (errors[k] ? `${k}-error` : undefined)

  return (
    <section className="page narrow">
      <p className="eyebrow mono">Sheet 04 · Enquire</p>
      <h1 tabIndex={-1}>Register interest in a plot</h1>
      <p className="lede">Tell us which plots you'd like and how you'd pay. Reserved plots can still be chosen: if a reservation falls through, you'll be next.</p>

      {errorIds.length > 0 && (
        <div className="error-summary" ref={summary} tabIndex={-1} role="alert" aria-labelledby="error-title">
          <h2 id="error-title">There {errorIds.length === 1 ? 'is a problem' : `are ${errorIds.length} problems`}</h2>
          <ul>{errorIds.map((k) => <li key={k}><a href={`#field-${k}`} onClick={(e) => { e.preventDefault(); document.getElementById(`field-${k}`)?.focus() }}>{errors[k]}</a></li>)}</ul>
        </div>
      )}

      <form className="form" noValidate onSubmit={submit}>
        <div className={`field${errors.name ? ' has-error' : ''}`}>
          <label htmlFor="field-name">Full name</label>
          {errors.name && <p className="field__error" id="name-error">{errors.name}</p>}
          <input id="field-name" autoComplete="name" value={form.name} onChange={set('name')} aria-invalid={!!errors.name} aria-describedby={describe('name')} />
        </div>
        <div className={`field${errors.email ? ' has-error' : ''}`}>
          <label htmlFor="field-email">Email</label>
          {errors.email && <p className="field__error" id="email-error">{errors.email}</p>}
          <input id="field-email" type="email" autoComplete="email" spellCheck="false" value={form.email} onChange={set('email')} aria-invalid={!!errors.email} aria-describedby={describe('email')} />
        </div>
        <div className={`field${errors.phone ? ' has-error' : ''}`}>
          <label htmlFor="field-phone">Phone <span className="optional">(optional)</span></label>
          {errors.phone && <p className="field__error" id="phone-error">{errors.phone}</p>}
          <input id="field-phone" type="tel" autoComplete="tel" value={form.phone} onChange={set('phone')} aria-invalid={!!errors.phone} aria-describedby={describe('phone')} />
        </div>
        <fieldset className={`field${errors.plots ? ' has-error' : ''}`} aria-describedby={describe('plots')}>
          <legend>Plots you're interested in</legend>
          {errors.plots && <p className="field__error" id="plots-error">{errors.plots}</p>}
          <div className="plot-picks">
            {open.map((p, i) => (
              <label key={p.id} className="check">
                <input id={i === 0 ? 'field-plots' : undefined} type="checkbox" checked={form.plots.includes(p.id)} onChange={() => togglePlot(p.id)} />
                <span>Plot {p.id} <small className="mono">{p.side === 'north' ? 'N' : 'S'} · {formatGbp(p.price)} · {STATUS_LABEL[p.status]}</small></span>
              </label>
            ))}
          </div>
          {shortlist.length > 0 && (
            <p className="small">Your shortlist: {shortlist.map((id) => (
              <button key={id} type="button" className="chip" onClick={() => toggle(id)} aria-label={`Remove plot ${id} from shortlist`}>Plot {id} ✕</button>
            ))}</p>
          )}
        </fieldset>
        <div className={`field${errors.budget ? ' has-error' : ''}`}>
          <label htmlFor="field-budget">Total budget, land and build</label>
          {errors.budget && <p className="field__error" id="budget-error">{errors.budget}</p>}
          <select id="field-budget" value={form.budget} onChange={set('budget')} aria-invalid={!!errors.budget} aria-describedby={describe('budget')}>
            <option value="">Choose…</option>
            {BUDGETS.map((b) => <option key={b}>{b}</option>)}
          </select>
        </div>
        <fieldset className={`field${errors.finance ? ' has-error' : ''}`} aria-describedby={describe('finance')}>
          <legend>How will you pay?</legend>
          {errors.finance && <p className="field__error" id="finance-error">{errors.finance}</p>}
          {FINANCE.map((f, i) => (
            <label key={f} className="check">
              <input id={i === 0 ? 'field-finance' : undefined} type="radio" name="finance" value={f} checked={form.finance === f} onChange={set('finance')} />
              <span>{f}</span>
            </label>
          ))}
        </fieldset>
        <label className="check">
          <input type="checkbox" checked={form.register} onChange={set('register')} />
          <span>I'm on Ashby Cottrell's Right to Build register</span>
        </label>
        <div className={`field${errors.message ? ' has-error' : ''}`}>
          <label htmlFor="field-message">Anything else <span className="optional">(optional)</span></label>
          {errors.message && <p className="field__error" id="message-error">{errors.message}</p>}
          <textarea id="field-message" rows="4" value={form.message} onChange={set('message')} aria-invalid={!!errors.message} aria-describedby={describe('message')} />
          <p className="small mono">{form.message.length} / 1,000</p>
        </div>
        <button className="button" type="submit">Send enquiry</button>
        <p className="small">Demonstration only: this form sends nothing.</p>
      </form>
    </section>
  )
}
