import { useMemo, useState } from 'react'
import { ApiError, paths, request } from '../api.js'
import NestingStrip from '../components/NestingStrip.jsx'
import NumberField from '../components/NumberField.jsx'
import PlanDrawing from '../components/PlanDrawing.jsx'
import PriceTicket from '../components/PriceTicket.jsx'
import { Swatch } from '../components/Grain.jsx'
import { CATALOGUE as C } from '../lib/catalogue.js'
import { designFromSearch, searchFromDesign, withShape } from '../lib/designUrl.js'
import { evaluate } from '../lib/engine.js'
import { poundsWhole } from '../lib/format.js'
import { navigate, useLocation } from '../router.jsx'

const RUN_LABELS = {
  straight: ['Worktop A, along the wall'],
  l: ['Back run A', 'Right-hand return B'],
  u: ['Back run A', 'Left-hand return B', 'Right-hand return C'],
}

function ShapeIcon({ shape }) {
  const d = { straight: 'M4 10h40v10H4z', l: 'M4 6h40v10H34v26H4z', u: 'M4 6h40v30h-10V16H14v20H4z' }
  return (
    <svg viewBox="0 0 48 42" aria-hidden="true" className="shape-icon">
      <path d={d[shape]} />
    </svg>
  )
}

function EdgeIcon({ edge }) {
  const d = { square: 'M2 4h30v16H2', pencil: 'M2 4h26q4 0 4 4v8q0 4-4 4H2', bullnose: 'M2 4h22a8 8 0 0 1 0 16H2' }
  return (
    <svg viewBox="0 0 36 24" aria-hidden="true" className="edge-icon">
      <path d={d[edge]} />
    </svg>
  )
}

function Choice({ name, value, checked, onChange, children }) {
  return (
    <label className={checked ? 'choice is-checked' : 'choice'}>
      <input type="radio" name={name} value={value} checked={checked} onChange={() => onChange(value)} />
      {children}
    </label>
  )
}

function SaveForm({ design, ok, refCode, revision }) {
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [note, setNote] = useState('')
  const [state, setState] = useState({ status: 'idle', error: null, fields: {} })
  const editing = Boolean(refCode)

  async function submit(event) {
    event.preventDefault()
    const fields = {}
    if (!editing && !name.trim()) fields['customer.name'] = 'Tell us who the quote is for'
    if (!editing && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) fields['customer.email'] = 'Enter an email address like name@example.com'
    if (Object.keys(fields).length) {
      setState({ status: 'idle', error: null, fields })
      return
    }
    setState({ status: 'saving', error: null, fields: {} })
    try {
      const saved = editing
        ? await request(paths.quote(refCode), { method: 'PUT', body: { design, note }, headers: { 'If-Match': String(revision) } })
        : await request(paths.quotes(), { method: 'POST', body: { design, customer: { name: name.trim(), email } } })
      navigate(`/quote/${saved.ref}`)
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      const list = Array.isArray(err.details) ? err.details : []
      const apiFields = Object.fromEntries(list.filter((d) => d.field).map((d) => [d.field, d.message]))
      const message =
        err.code === 'stale_revision'
          ? `Someone saved a newer revision of ${refCode} while you were drawing. Open the quote to see it, then edit that one.`
          : err.code === 'quote_locked'
            ? `${refCode} is already booked into the workshop, so it can no longer change.`
            : err.message
      setState({ status: 'error', error: message, fields: apiFields })
    }
  }

  return (
    <form className="save" onSubmit={submit} noValidate aria-labelledby="save-title">
      <h2 id="save-title">{editing ? `Save as revision ${revision + 1} of ${refCode}` : 'Save this as a quote'}</h2>
      {editing ? (
        <div className="field">
          <label htmlFor="note">What changed? (optional)</label>
          <input id="note" value={note} maxLength={200} onChange={(e) => setNote(e.target.value)} />
        </div>
      ) : (
        <>
          <div className={state.fields['customer.name'] ? 'field field--error' : 'field'}>
            <label htmlFor="name">Your name</label>
            <input id="name" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)}
              aria-invalid={state.fields['customer.name'] ? true : undefined} aria-describedby={state.fields['customer.name'] ? 'name-error' : undefined} />
            {state.fields['customer.name'] ? <p className="field__error" id="name-error">{state.fields['customer.name']}</p> : null}
          </div>
          <div className={state.fields['customer.email'] ? 'field field--error' : 'field'}>
            <label htmlFor="email">Email</label>
            <input id="email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)}
              aria-invalid={state.fields['customer.email'] ? true : undefined} aria-describedby={state.fields['customer.email'] ? 'email-error' : undefined} />
            {state.fields['customer.email'] ? <p className="field__error" id="email-error">{state.fields['customer.email']}</p> : null}
          </div>
        </>
      )}
      {state.error ? (
        <p className="notice notice--error" role="alert">
          {state.error}
        </p>
      ) : null}
      <button type="submit" className="button" disabled={!ok || state.status === 'saving'}>
        {state.status === 'saving' ? 'Saving…' : editing ? 'Save revision' : 'Save quote'}
      </button>
      {!ok ? <p className="hint">Fix the drawing first: the problems are listed next to the fields.</p> : null}
    </form>
  )
}

export default function Designer() {
  const { search } = useLocation()
  const params = new URLSearchParams(search)
  const refCode = params.get('ref')
  const revision = Number.parseInt(params.get('rev') ?? '0', 10) || 0
  const [design, setDesign] = useState(() => designFromSearch(search))
  const result = useMemo(() => evaluate(design), [design])
  const errors = Object.fromEntries(result.problems.map((p) => [p.field, p.message]))
  const badPieces = result.problems
    .map((p) => /^runs\.(\d)/.exec(p.field)?.[1])
    .filter(Boolean)
    .map((i) => 'ABC'[Number(i)])

  function update(next) {
    setDesign(next)
    navigate(`/design${searchFromDesign(next, { ref: refCode, rev: refCode ? revision : null })}`, { replace: true })
  }
  const set = (key) => (value) => update({ ...design, [key]: value })
  const setRun = (i, key) => (value) => update({ ...design, runs: design.runs.map((r, k) => (k === i ? { ...r, [key]: value } : r)) })
  const setCut = (i, key, value) => update({ ...design, cutouts: design.cutouts.map((c, k) => (k === i ? { ...c, [key]: value } : c)) })

  return (
    <div className="designer">
      <header className="page-head">
        <p className="eyebrow">{refCode ? `Editing ${refCode}, revision ${revision}` : 'Worktop designer'}</p>
        <h1>Draw your worktop</h1>
        <p className="lede">
          Give us the wall lengths and where the sink and hob go. We work out how your pieces come out of our boards, and the
          price follows the boards, not just the area.
        </p>
      </header>

      <div className="designer__grid">
        <form className="controls" onSubmit={(e) => e.preventDefault()} aria-label="Worktop details">
          <fieldset>
            <legend>Shape</legend>
            <div className="choices choices--shape">
              {['straight', 'l', 'u'].map((shape) => (
                <Choice key={shape} name="shape" value={shape} checked={design.shape === shape} onChange={(v) => update(withShape(design, v))}>
                  <ShapeIcon shape={shape} />
                  <span>{{ straight: 'Straight', l: 'L-shape', u: 'U-shape' }[shape]}</span>
                </Choice>
              ))}
            </div>
            {errors.runs ? <p className="field__error">{errors.runs}</p> : null}
          </fieldset>

          <fieldset>
            <legend>Measurements</legend>
            <p className="hint">Measure returns from the back wall. Depth is front to back; 600 to 620 mm suits most kitchens.</p>
            {design.runs.map((run, i) => (
              <div className="run" key={RUN_LABELS[design.shape][i]}>
                <p className="run__name">{RUN_LABELS[design.shape][i]}</p>
                <NumberField id={`run-${i}-length`} label="Length" value={run.length} onChange={setRun(i, 'length')} error={errors[`runs.${i}.length`]} />
                <NumberField id={`run-${i}-depth`} label="Depth" value={run.depth} onChange={setRun(i, 'depth')} error={errors[`runs.${i}.depth`]} />
              </div>
            ))}
          </fieldset>

          <fieldset>
            <legend>Timber</legend>
            <div className="choices choices--timber">
              {Object.entries(C.timbers).map(([key, t]) => (
                <Choice key={key} name="timber" value={key} checked={design.timber === key} onChange={set('timber')}>
                  <Swatch timber={key} size={56} />
                  <span>{t.name}</span>
                </Choice>
              ))}
            </div>
            <div className="choices choices--inline" role="radiogroup" aria-label="Thickness">
              {[40, 30].map((t) => (
                <Choice key={t} name="thickness" value={t} checked={design.thickness === t} onChange={set('thickness')}>
                  <span>{t} mm thick</span>
                </Choice>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend>Edge and finish</legend>
            <div className="choices choices--inline" role="radiogroup" aria-label="Front edge">
              {Object.entries(C.edges).map(([key, e]) => (
                <Choice key={key} name="edge" value={key} checked={design.edge === key} onChange={set('edge')}>
                  <EdgeIcon edge={key} />
                  <span>{e.name}</span>
                </Choice>
              ))}
            </div>
            <div className="choices choices--inline" role="radiogroup" aria-label="Finish">
              {Object.entries(C.finishes).map(([key, f]) => (
                <Choice key={key} name="finish" value={key} checked={design.finish === key} onChange={set('finish')}>
                  <span>{f.name}</span>
                </Choice>
              ))}
            </div>
          </fieldset>

          <fieldset>
            <legend>Cut-outs</legend>
            {design.cutouts.length === 0 ? <p className="hint">No cut-outs yet. Most kitchens have a sink and a hob.</p> : null}
            <ol className="cutouts">
              {design.cutouts.map((c, i) => (
                <li key={i} className={errors[`cutouts.${i}`] ? 'cutout-row cutout-row--error' : 'cutout-row'}>
                  <div className="field">
                    <label htmlFor={`cut-${i}-kind`}>Cut-out {i + 1}</label>
                    <select id={`cut-${i}-kind`} value={c.kind} onChange={(e) => setCut(i, 'kind', e.target.value)}>
                      {Object.entries(C.cutouts).map(([key, k]) => (
                        <option key={key} value={key}>
                          {k.name} ({k.width} mm)
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor={`cut-${i}-piece`}>In piece</label>
                    <select id={`cut-${i}-piece`} value={c.piece} onChange={(e) => setCut(i, 'piece', Number(e.target.value))}>
                      {design.runs.map((_, k) => (
                        <option key={k} value={k}>
                          {'ABC'[k]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <NumberField id={`cut-${i}-offset`} label="Centre from left or corner end" value={c.offset}
                    onChange={(v) => setCut(i, 'offset', v)} error={errors[`cutouts.${i}`]} />
                  <button type="button" className="link-button" onClick={() => update({ ...design, cutouts: design.cutouts.filter((_, k) => k !== i) })}>
                    Remove cut-out {i + 1}
                  </button>
                </li>
              ))}
            </ol>
            {design.cutouts.length < 8 ? (
              <button type="button" className="button button--ghost"
                onClick={() => update({ ...design, cutouts: [...design.cutouts, { kind: 'hob', piece: 0, offset: Math.round(design.runs[0].length / 2) }] })}>
                Add a cut-out
              </button>
            ) : null}
          </fieldset>

          <fieldset>
            <legend>Delivery</legend>
            <div className={errors.postcode ? 'field field--error' : 'field'}>
              <label htmlFor="postcode">Delivery postcode</label>
              <input id="postcode" value={design.postcode} autoComplete="postal-code" maxLength={9}
                onChange={(e) => update({ ...design, postcode: e.target.value.toUpperCase() })}
                aria-invalid={errors.postcode ? true : undefined} aria-describedby={errors.postcode ? 'postcode-error' : 'postcode-hint'} />
              {errors.postcode ? <p className="field__error" id="postcode-error">{errors.postcode}</p> : <p className="hint" id="postcode-hint">Our own van covers Sheffield and about an hour around it; elsewhere we send a pallet.</p>}
            </div>
            <label className="check">
              <input type="checkbox" checked={design.fitting} onChange={(e) => update({ ...design, fitting: e.target.checked })}
                aria-describedby={errors.fitting ? 'fitting-error' : undefined} />
              <span>Template and fit it for me</span>
            </label>
            {errors.fitting ? <p className="field__error" id="fitting-error">{errors.fitting}</p> : null}
          </fieldset>
        </form>

        <section className="board" aria-labelledby="board-title">
          <h2 id="board-title" className="visually-hidden">
            Drawing and price
          </h2>
          <div className="board__sheet">
            <PlanDrawing design={design} highlight={badPieces} />
          </div>
          <div aria-live="polite" className="board__status">
            {result.ok ? (
              <p className="notice notice--ok">
                We can make this. Estimate <strong>{poundsWhole(result.price.total_pence)}</strong> including VAT.
              </p>
            ) : (
              <div className="notice notice--error">
                <p>
                  <strong>
                    {result.problems.length} thing{result.problems.length === 1 ? '' : 's'} to fix
                  </strong>{' '}
                  before we can price this:
                </p>
                <ul>
                  {result.problems.map((p) => (
                    <li key={`${p.field}-${p.code}`}>{p.message}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {result.ok ? (
            <>
              <NestingStrip nesting={result.price.nesting} timber={design.timber} />
              <PriceTicket price={result.price} caption="Estimate" />
            </>
          ) : null}
          <SaveForm design={design} ok={result.ok} refCode={refCode} revision={revision} />
        </section>
      </div>
    </div>
  )
}
