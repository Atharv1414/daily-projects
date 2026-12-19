import { useMemo, useRef, useState } from 'react'
import PostcodeForm from '../components/PostcodeForm.jsx'
import { api, ApiError, idempotencyKey, useApi } from '../lib/api.js'
import { previewPledge } from '../lib/businessCase.js'
import { monthName, percent, pounds, STATUS_LABEL } from '../lib/format.js'
import { Link, useRouter } from '../lib/router.jsx'

function StreetSearch() {
  const [q, setQ] = useState('')
  const [results, setResults] = useState(null)
  const [error, setError] = useState('')
  return (
    <form
      className="street-search"
      onSubmit={async (event) => {
        event.preventDefault()
        try {
          setError('')
          setResults(await api(`/streets?q=${encodeURIComponent(q)}`))
        } catch (e) {
          setResults(null)
          setError(e.message)
        }
      }}
    >
      <label htmlFor="street-q">Or search by street name</label>
      <div className="postcode__row">
        <input id="street-q" className="postcode__input" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="button button--quiet" type="submit">
          Find street
        </button>
      </div>
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      {results && (
        <ul className="street-results" aria-live="polite">
          {results.length === 0 && <li>No streets match that name.</li>}
          {results.map((r) => (
            <li key={r.postcode}>
              <Link to={`/check?postcode=${encodeURIComponent(r.postcode)}`}>
                {r.street}, {r.postcode}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </form>
  )
}

function Field({ id, label, error, children, hint }) {
  return (
    <div className={`field${error ? ' field--error' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {hint && (
        <p className="field__hint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
      {children}
      {error && (
        <p className="field-error" id={`${id}-error`}>
          {error}
        </p>
      )}
    </div>
  )
}

function validate(form) {
  const errors = {}
  if (!form.plan) errors.plan = 'Choose a plan.'
  if (form.name.trim().length < 2) errors.name = 'Enter your name.'
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email.trim())) errors.email = 'Enter an email address like name@example.org.'
  if (!form.consent) errors.consent = 'Tick the box so we can tell you about the build.'
  return errors
}

function PledgeForm({ premise, area, plans, onDone }) {
  const allowed = plans.filter((p) => premise.plans.includes(p.code))
  const [form, setForm] = useState({ plan: '', name: '', email: '', consent: false })
  const [errors, setErrors] = useState({})
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const key = useRef(idempotencyKey())
  const summaryRef = useRef(null)
  const plan = allowed.find((p) => p.code === form.plan)
  const preview = plan ? previewPledge(area, plan, premise.voucher_pence) : null
  const set = (field) => (e) => setForm({ ...form, [field]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  async function submit(event) {
    event.preventDefault()
    const found = validate(form)
    setErrors(found)
    setFailure('')
    if (Object.keys(found).length) {
      requestAnimationFrame(() => summaryRef.current?.focus())
      return
    }
    setBusy(true)
    try {
      const result = await api('/pledges', {
        method: 'POST',
        headers: { 'Idempotency-Key': key.current },
        body: { premise_id: premise.id, plan: form.plan, name: form.name, email: form.email, consent: form.consent },
      })
      onDone(result)
    } catch (e) {
      setFailure(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  const errorList = Object.values(errors)
  return (
    <form className="pledge" noValidate onSubmit={submit} aria-labelledby="pledge-title">
      <h2 id="pledge-title">Pledge for {premise.address}</h2>
      {errorList.length > 0 && (
        <div className="notice notice--error" role="alert" tabIndex={-1} ref={summaryRef}>
          <p>Please fix {errorList.length === 1 ? 'one thing' : `${errorList.length} things`}:</p>
          <ul>
            {errorList.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      )}
      <fieldset className="plans" aria-describedby={errors.plan ? 'plan-error' : undefined}>
        <legend>Which service would you take?</legend>
        <div className="plans__grid">
          {allowed.map((p) => (
            <label key={p.code} className={`plan${form.plan === p.code ? ' is-chosen' : ''}`}>
              <input type="radio" name="plan" value={p.code} checked={form.plan === p.code} onChange={set('plan')} />
              <span className="plan__name">{p.name}</span>
              <span className="plan__speed">
                {p.download_mbps} Mb/s down, {p.upload_mbps} up
              </span>
              <span className="plan__price">{pounds(p.monthly_pence, { exact: true })} a month</span>
            </label>
          ))}
        </div>
        {errors.plan && (
          <p className="field-error" id="plan-error">
            {errors.plan}
          </p>
        )}
      </fieldset>

      {preview && (
        <section className={`preview${preview.triggers ? ' preview--go' : ''}`} aria-live="polite" aria-label="What your pledge does">
          {preview.triggers ? (
            <p>
              <strong>Your pledge would tip {area.name} over both lines.</strong> It takes the area to{' '}
              {percent(preview.after.take_up, 1)} of premises, and the build would be booked straight away.
            </p>
          ) : area.status !== 'gathering' ? (
            <p>
              {area.name} is already confirmed. Your pledge becomes an order when the build reaches your street.
            </p>
          ) : (
            <p>
              Your pledge takes {area.name} from {percent(preview.before.take_up, 1)} to {percent(preview.after.take_up, 1)}.{' '}
              {preview.after.pledges_still_needed > 0
                ? `${preview.after.pledges_still_needed} more after you.`
                : 'Enough people, but the pledges still need to cover more of the cost.'}
              {premise.voucher_pence > 0 && ` Your rural voucher adds ${pounds(premise.voucher_pence)} to the build fund.`}
            </p>
          )}
        </section>
      )}

      <Field id="name" label="Your name" error={errors.name}>
        <input id="name" value={form.name} onChange={set('name')} autoComplete="name" aria-invalid={errors.name ? 'true' : undefined} aria-describedby={errors.name ? 'name-error' : undefined} />
      </Field>
      <Field id="email" label="Email" error={errors.email} hint="We only use it to tell you about the build.">
        <input
          id="email"
          type="email"
          value={form.email}
          onChange={set('email')}
          autoComplete="email"
          aria-invalid={errors.email ? 'true' : undefined}
          aria-describedby={errors.email ? 'email-hint email-error' : 'email-hint'}
        />
      </Field>
      <div className={`check${errors.consent ? ' field--error' : ''}`}>
        <input id="consent" type="checkbox" checked={form.consent} onChange={set('consent')} aria-invalid={errors.consent ? 'true' : undefined} aria-describedby={errors.consent ? 'consent-error' : undefined} />
        <label htmlFor="consent">I agree to be contacted about the build in my area. I can withdraw my pledge at any time before it.</label>
        {errors.consent && (
          <p className="field-error" id="consent-error">
            {errors.consent}
          </p>
        )}
      </div>
      {failure && (
        <p className="notice notice--error" role="alert">
          {failure}
        </p>
      )}
      <button className="button button--strand" type="submit" disabled={busy}>
        {busy ? 'Sending…' : 'Pledge for this address'}
      </button>
    </form>
  )
}

function Confirmation({ result }) {
  const event = result.triggered_build
  return (
    <section className="confirmation" role="status" aria-labelledby="done-title">
      <h2 id="done-title">Thank you, your pledge is in</h2>
      <dl className="confirmation__codes">
        <div>
          <dt>Pledge reference</dt>
          <dd>{result.reference}</dd>
        </div>
        <div>
          <dt>Withdraw code</dt>
          <dd>{result.withdraw_code}</dd>
        </div>
      </dl>
      <p>Keep the withdraw code: it is the only way to cancel the pledge, and we only show it once.</p>
      {event ? (
        <p className="confirmation__go">
          <strong>You tipped it.</strong> {result.area.name} has met both thresholds and is booked for {monthName(event.build_month)}.
        </p>
      ) : (
        <p>
          {result.area.name} is now at {percent(result.area.take_up, 1)}.{' '}
          {result.area.status === 'gathering' && result.area.pledges_still_needed > 0 && `${result.area.pledges_still_needed} more pledges are needed.`}
        </p>
      )}
      <Link to={`/areas/${result.area.code}`} className="button button--quiet">
        See {result.area.name}
      </Link>
    </section>
  )
}

export default function Check() {
  const { search, navigate } = useRouter()
  const params = useMemo(() => new URLSearchParams(search), [search])
  const postcode = params.get('postcode')
  const premiseId = Number(params.get('premise')) || null
  const lookup = useApi(postcode ? `/premises?postcode=${encodeURIComponent(postcode)}` : null)
  const premise = lookup.data?.premises.find((p) => p.id === premiseId) ?? null
  const area = useApi(premise ? `/areas/${premise.area}` : null)
  const plans = useApi(premise ? '/plans' : null)
  const [result, setResult] = useState(null)

  return (
    <div className="check-page">
      <header className="page-head">
        <p className="eyebrow">Check your address</p>
        <h1 tabIndex={-1}>Is fibre coming to your door?</h1>
        <p className="lede">Find your address to see your area's progress and pledge in under a minute.</p>
      </header>
      <div className="check-page__search">
        <PostcodeForm key={postcode} initial={postcode ?? ''} button="Find addresses" />
        <StreetSearch />
      </div>

      {lookup.loading && <p className="loading">Looking up {postcode}…</p>}
      {lookup.error && (
        <p className="notice notice--error" role="alert">
          {lookup.error.message}
        </p>
      )}
      {lookup.data && !result && (
        <fieldset className="addresses">
          <legend>
            Addresses at {lookup.data.postcode} ({lookup.data.premises.length})
          </legend>
          <ul className="addresses__list">
            {lookup.data.premises.map((p) => (
              <li key={p.id}>
                <label className={`address${p.id === premiseId ? ' is-chosen' : ''}`}>
                  <input
                    type="radio"
                    name="premise"
                    checked={p.id === premiseId}
                    onChange={() => navigate(`/check?postcode=${encodeURIComponent(lookup.data.postcode)}&premise=${p.id}`, { replace: true })}
                  />
                  <span className="address__text">{p.address}</span>
                  <span className="address__tags">
                    {p.kind === 'business' && <span className="tag">Business</span>}
                    {p.pledged && <span className="tag tag--lit">Pledged</span>}
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      )}

      {premise && !result && (
        <div className="check-page__detail">
          {premise.pledged ? (
            <p className="notice">Someone at {premise.address} has already pledged. One pledge per address is all we need.</p>
          ) : premise.area_status === 'live' ? (
            <p className="notice">Fibre is already live in this area. You can order a service straight away.</p>
          ) : area.data && plans.data ? (
            <PledgeForm premise={premise} area={area.data} plans={plans.data.plans} onDone={setResult} />
          ) : (
            (area.error || plans.error) && (
              <p className="notice notice--error" role="alert">
                {(area.error || plans.error).message}
              </p>
            )
          )}
          {area.data && (
            <aside className="area-card" aria-label={`${area.data.name} at a glance`}>
              <h2>{area.data.name}</h2>
              <p className="chip">{STATUS_LABEL[area.data.status]}</p>
              <p>
                {area.data.pledged} of {area.data.premises} premises pledged ({percent(area.data.take_up, 1)}).
              </p>
              <Link to={`/areas/${area.data.code}`}>See every street in {area.data.name}</Link>
            </aside>
          )}
        </div>
      )}
      {result && <Confirmation result={result} />}
    </div>
  )
}
