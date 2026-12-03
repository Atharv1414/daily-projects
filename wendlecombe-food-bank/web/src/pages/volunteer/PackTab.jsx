import { useEffect, useState } from 'react'
import { paths, request, useResource } from '../../api.js'
import { ErrorNote, Loading } from '../../components/Layout.jsx'
import { formatDate, formatShortDate, plural } from '../../lib/format.js'
import { setSearchParam, useSearchParam } from '../../router.jsx'

const DIET_TEXT = { vegetarian: 'Vegetarian', no_pork: 'No pork', gluten_free: 'Gluten free', no_cooker: 'No cooker' }

function household(v) {
  const people = [plural(v.adults, 'adult'), v.children ? plural(v.children, 'child', 'children') : null]
  return people.filter(Boolean).join(', ')
}

function VoucherList({ vouchers, selected }) {
  if (vouchers.length === 0) return <p>No referrals are waiting. Put the kettle on.</p>
  return (
    <ul className="vouchers">
      {vouchers.map((v) => (
        <li key={v.code}>
          <button
            type="button"
            className="voucher"
            aria-pressed={selected === v.code}
            onClick={() => setSearchParam('voucher', v.code)}
          >
            <span className="voucher__code">{v.code}</span>
            <span>{household(v)}</span>
            <span className="voucher__meta">
              {v.agency} · use by {formatShortDate(v.expires_on)}
            </span>
            {v.diets.length > 0 && <span className="voucher__diets">{v.diets.map((d) => DIET_TEXT[d]).join(', ')}</span>}
            {v.redemptions_in_window >= 3 && <span className="pill pill--low">Needs a coordinator</span>}
          </button>
        </li>
      ))}
    </ul>
  )
}

function PlanView({ plan }) {
  return (
    <>
      <p className="plan__summary">
        {plan.items_packed} of {plan.items_wanted} items ({plan.kilograms} kg) for {household(plan)}
        {plan.diets.length > 0 && <> · {plan.diets.map((d) => DIET_TEXT[d]).join(', ')}</>}
      </p>
      {plan.short.length > 0 && (
        <div className="status status--warn" role="note">
          <p>Not enough on the shelves for:</p>
          <ul>
            {plan.short.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </div>
      )}
      <ol className="pick-list">
        {plan.lines.map((line) => (
          <li key={`${line.category}-${line.substituted_from ?? ''}`} className="pick-list__line">
            <p className="pick-list__head">
              <span>{line.label}</span>
              <span>
                {line.packed}/{line.wanted}
              </span>
            </p>
            {line.substituted_from && <p className="pick-list__sub">Instead of {line.substituted_from.replace('_', ' ')}</p>}
            <ul>
              {line.allocations.map((a) => (
                <li key={a.batch_id}>
                  {a.quantity} × {a.name} <span className="pick-list__batch">from {a.batch_id}, best before {formatDate(a.best_before)}</span>
                  {a.past_best_before && <span className="pill pill--low">Past best-before: check it</span>}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </>
  )
}

export default function PackTab({ session }) {
  const awaiting = useResource(paths.awaiting(), session.token)
  const code = useSearchParam('voucher')
  const [override, setOverride] = useState(false)
  const [plan, setPlan] = useState({ status: 'idle' })
  const [packed, setPacked] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!code) return undefined
    let live = true
    setPlan({ status: 'loading' })
    setPacked(null)
    request(paths.plan(), { method: 'POST', token: session.token, body: { voucher: code, override_review: override } })
      .then((data) => live && setPlan({ status: 'ready', data }))
      .catch((error) => live && setPlan({ status: 'error', error }))
    return () => {
      live = false
    }
  }, [code, override, session.token])

  const pack = async () => {
    setBusy(true)
    try {
      const parcel = await request(paths.parcels(), {
        method: 'POST',
        token: session.token,
        body: { voucher: code, override_review: override },
      })
      setPacked(parcel)
      awaiting.reload()
    } catch (error) {
      setPlan({ status: 'error', error })
    } finally {
      setBusy(false)
    }
  }

  const collect = async () => {
    setBusy(true)
    try {
      setPacked(await request(paths.collect(packed.id), { method: 'POST', token: session.token }))
    } catch (error) {
      setPlan({ status: 'error', error })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`pack ${code ? 'pack--selected' : ''}`}>
      <section aria-labelledby="awaiting-heading">
        <h2 id="awaiting-heading">Today’s referrals</h2>
        {awaiting.status === 'loading' && <Loading />}
        {awaiting.status === 'error' && <ErrorNote error={awaiting.error} onRetry={awaiting.reload} />}
        {awaiting.data && <VoucherList vouchers={awaiting.data} selected={code} />}
      </section>
      <section className="pack__plan panel" aria-labelledby="plan-heading" aria-live="polite">
        <h2 id="plan-heading">{code ? `Parcel for ${code}` : 'Choose a referral'}</h2>
        {!code && <p>Pick a voucher to see a pick list, taken from the shelves in date order.</p>}
        {packed && (
          <div className="status status--done" role="status">
            <p>
              Parcel <strong>{packed.id}</strong> is {packed.status}. {plural(packed.items_packed, 'item')} taken off the
              shelves.
            </p>
            {packed.status === 'packed' && (
              <button type="button" className="button" onClick={collect} disabled={busy}>
                Mark as collected
              </button>
            )}
          </div>
        )}
        {!packed && plan.status === 'loading' && <Loading label="Working out the pick list" />}
        {!packed && plan.status === 'error' && (
          <div className="status status--error" role="alert">
            <p>{plan.error.message}</p>
            {plan.error.code === 'needs_review' && session.role === 'coordinator' && (
              <label className="check">
                <input type="checkbox" checked={override} onChange={(e) => setOverride(e.target.checked)} />
                I have spoken with this household and approve another parcel
              </label>
            )}
            {plan.error.code === 'needs_review' && session.role !== 'coordinator' && (
              <p>Please ask the coordinator on shift to sign in and approve it.</p>
            )}
          </div>
        )}
        {!packed && plan.status === 'ready' && (
          <>
            <PlanView plan={plan.data} />
            <button type="button" className="button" onClick={pack} disabled={busy}>
              {busy ? 'Packing…' : 'Pack this parcel'}
            </button>
          </>
        )}
      </section>
    </div>
  )
}
