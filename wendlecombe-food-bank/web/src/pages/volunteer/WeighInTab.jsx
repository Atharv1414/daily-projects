import { useEffect, useMemo, useRef, useState } from 'react'
import { paths, request, useResource } from '../../api.js'
import { ErrorNote, Loading } from '../../components/Layout.jsx'
import { emptyRow, newIdempotencyKey, toPayload, validateDonation } from '../../lib/donation.js'

const SOURCES = [
  ['supermarket', 'Supermarket collection point'],
  ['church', 'Church'],
  ['school', 'School'],
  ['public', 'Member of the public'],
  ['business', 'Business or appeal'],
]

function firstInvalid(errors) {
  if (errors.source) return 'source'
  if (errors.donor) return 'donor'
  const rows = errors.rows ?? []
  for (let i = 0; i < rows.length; i += 1) {
    if (rows[i].sku) return `sku-${i}`
    if (rows[i].quantity) return `qty-${i}`
    if (rows[i].bestBefore) return `bb-${i}`
  }
  return null
}

export default function WeighInTab({ session, today = new Date().toISOString().slice(0, 10) }) {
  const catalogue = useResource(paths.catalogue())
  const [form, setForm] = useState({ source: '', donor: '', rows: [emptyRow()] })
  const [errors, setErrors] = useState({})
  const [receipt, setReceipt] = useState(null)
  const [failure, setFailure] = useState(null)
  const [busy, setBusy] = useState(false)
  // One key per donation: a retry after a dropped connection cannot add the stock twice.
  const key = useRef(newIdempotencyKey())
  // After a failed check, focus moves to the first field that needs fixing (once rendered).
  const [focusTarget, setFocusTarget] = useState(null)
  useEffect(() => {
    if (focusTarget) document.getElementById(focusTarget.id)?.focus()
  }, [focusTarget])

  const groups = useMemo(() => {
    if (!catalogue.data) return []
    return catalogue.data.categories.map((c) => ({
      ...c,
      items: catalogue.data.items.filter((i) => i.category === c.category),
    }))
  }, [catalogue.data])

  const setRow = (index, patch) =>
    setForm((f) => ({ ...f, rows: f.rows.map((r, i) => (i === index ? { ...r, ...patch } : r)) }))

  const submit = async (event) => {
    event.preventDefault()
    const check = validateDonation(form, today)
    setErrors(check.errors)
    setFailure(null)
    if (!check.valid) {
      setFocusTarget({ id: firstInvalid(check.errors) })
      return
    }
    setBusy(true)
    try {
      const result = await request(paths.donations(), {
        method: 'POST',
        token: session.token,
        body: toPayload(form),
        headers: { 'Idempotency-Key': key.current },
      })
      setReceipt(result)
      setForm({ source: form.source, donor: form.donor, rows: [emptyRow()] })
      key.current = newIdempotencyKey()
    } catch (error) {
      setFailure(error)
    } finally {
      setBusy(false)
    }
  }

  if (catalogue.status === 'loading') return <Loading />
  if (catalogue.status === 'error') return <ErrorNote error={catalogue.error} onRetry={catalogue.reload} />

  return (
    <div className="weigh">
      <form className="weigh__form" onSubmit={submit} noValidate aria-labelledby="weigh-heading">
        <h2 id="weigh-heading">Weigh in a donation</h2>
        <div className="field">
          <label htmlFor="source">Where it came from</label>
          <select
            id="source"
            value={form.source}
            onChange={(e) => setForm({ ...form, source: e.target.value })}
            aria-invalid={errors.source ? 'true' : undefined}
            aria-describedby={errors.source ? 'source-error' : undefined}
          >
            <option value="">Choose…</option>
            {SOURCES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          {errors.source && <p id="source-error" className="field-error">{errors.source}</p>}
        </div>
        <div className="field">
          <label htmlFor="donor">Donor or collection point</label>
          <input
            id="donor"
            value={form.donor}
            onChange={(e) => setForm({ ...form, donor: e.target.value })}
            aria-invalid={errors.donor ? 'true' : undefined}
            aria-describedby={errors.donor ? 'donor-error' : undefined}
          />
          {errors.donor && <p id="donor-error" className="field-error">{errors.donor}</p>}
        </div>
        <fieldset className="rows">
          <legend>Items</legend>
          {form.rows.map((row, i) => {
            const e = errors.rows?.[i] ?? {}
            return (
              <div key={i} className="row">
                <div className="field">
                  <label htmlFor={`sku-${i}`}>Item {i + 1}</label>
                  <select
                    id={`sku-${i}`}
                    value={row.sku}
                    onChange={(ev) => setRow(i, { sku: ev.target.value })}
                    aria-invalid={e.sku ? 'true' : undefined}
                    aria-describedby={e.sku ? `sku-${i}-error` : undefined}
                  >
                    <option value="">Choose…</option>
                    {groups.map((g) => (
                      <optgroup key={g.category} label={g.label}>
                        {g.items.map((item) => (
                          <option key={item.sku} value={item.sku}>
                            {item.name}
                          </option>
                        ))}
                      </optgroup>
                    ))}
                  </select>
                  {e.sku && <p id={`sku-${i}-error`} className="field-error">{e.sku}</p>}
                </div>
                <div className="field field--narrow">
                  <label htmlFor={`qty-${i}`}>How many</label>
                  <input
                    id={`qty-${i}`}
                    type="number"
                    inputMode="numeric"
                    min="1"
                    max="500"
                    value={row.quantity}
                    onChange={(ev) => setRow(i, { quantity: ev.target.value })}
                    aria-invalid={e.quantity ? 'true' : undefined}
                    aria-describedby={e.quantity ? `qty-${i}-error` : undefined}
                  />
                  {e.quantity && <p id={`qty-${i}-error`} className="field-error">{e.quantity}</p>}
                </div>
                <div className="field">
                  <label htmlFor={`bb-${i}`}>Best before</label>
                  <input
                    id={`bb-${i}`}
                    type="date"
                    value={row.bestBefore}
                    onChange={(ev) => setRow(i, { bestBefore: ev.target.value })}
                    aria-invalid={e.bestBefore ? 'true' : undefined}
                    aria-describedby={e.bestBefore ? `bb-${i}-error` : undefined}
                  />
                  {e.bestBefore && <p id={`bb-${i}-error`} className="field-error">{e.bestBefore}</p>}
                </div>
                {form.rows.length > 1 && (
                  <button
                    type="button"
                    className="link-button row__remove"
                    onClick={() => setForm((f) => ({ ...f, rows: f.rows.filter((_, j) => j !== i) }))}
                  >
                    Remove<span className="visually-hidden"> item {i + 1}</span>
                  </button>
                )}
              </div>
            )
          })}
          <button
            type="button"
            className="button button--quiet"
            onClick={() => setForm((f) => ({ ...f, rows: [...f.rows, emptyRow()] }))}
          >
            Add another item
          </button>
        </fieldset>
        <button type="submit" className="button" disabled={busy}>
          {busy ? 'Saving…' : 'Add to stock'}
        </button>
        {failure && <ErrorNote error={failure} />}
      </form>
      <aside className="weigh__receipt panel panel--ticket" aria-live="polite">
        <h2>Receipt</h2>
        {!receipt && <p>Each donation gets a receipt number to write on the crate.</p>}
        {receipt && (
          <>
            <p className="receipt__id">{receipt.id}</p>
            <p>
              {receipt.items} items, {receipt.kilograms} kg from {receipt.donor}.
            </p>
            {receipt.rejected.length > 0 && (
              <div className="status status--warn">
                <p>Not added to stock (please put these aside for disposal):</p>
                <ul>
                  {receipt.rejected.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </aside>
    </div>
  )
}
