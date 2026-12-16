import { useEffect, useMemo, useReducer, useRef, useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import ChartEditor from '../components/ChartEditor.jsx'
import MiniChart from '../components/MiniChart.jsx'
import Pattern from '../components/Pattern.jsx'
import ShadePicker from '../components/ShadePicker.jsx'
import YokeCanvas from '../components/YokeCanvas.jsx'
import { addKit, PATTERN_PENCE } from '../lib/basket.js'
import { decode, encode, initialState, PRESETS, reduce } from '../lib/design.js'
import { MOTIFS, resolveMotif } from '../lib/motifs.js'
import { buildHash, parseHash, replaceQuery } from '../lib/router.js'
import { BALL, pounds, shade } from '../lib/yarn.js'
import { checkYoke, MAX_BANDS, planYoke, SIZES, TENSION, yarnNeeded } from '../lib/yoke.js'

const nameOf = (design) => PRESETS.find((p) => buildHash('', encode(p.design)) === buildHash('', encode(design)))?.name ?? 'Your yoke'

export default function Designer({ query }) {
  const [state, send] = useReducer(reduce, query, (q) => initialState(decode(q)))
  const [view, setView] = useState('above')
  const [message, setMessage] = useState('')
  const { design, selected } = state
  const plan = useMemo(() => planYoke(design), [design])
  const checks = useMemo(() => checkYoke(design, plan), [design, plan])
  const yarn = useMemo(() => yarnNeeded(design, plan), [design, plan])
  const balls = yarn.reduce((n, y) => n + y.balls, 0)
  const price = balls * BALL.pence + PATTERN_PENCE
  const name = nameOf(design)
  const blocked = checks.some((c) => c.level === 'stop') || design.bands.length === 0

  // The address always holds the design, so a bookmark or a pasted link opens the same yoke.
  useEffect(() => {
    if (parseHash(window.location.hash).path === '/design') replaceQuery('/design', encode(design))
  }, [design])
  useEffect(() => {
    const load = () => {
      const route = parseHash(window.location.hash)
      if (route.path === '/design') send({ type: 'load', design: decode(route.query) })
    }
    window.addEventListener('hashchange', load)
    return () => window.removeEventListener('hashchange', load)
  }, [])

  const say = (text) => {
    setMessage('')
    requestAnimationFrame(() => setMessage(text))
  }
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      say('Link copied. It opens this exact yoke.')
    } catch {
      say('Your browser blocked the copy. The link is in the address bar.')
    }
  }

  return (
    <>
      <div className="tool">
        <div className="tool__head">
          <h1 tabIndex={-1}>Design a yoke</h1>
          <label className="field field--inline">
            <span>Open</span>
            <select value="" onChange={(e) => send({ type: 'load', design: PRESETS.find((p) => p.id === e.target.value).design })}>
              <option value="" disabled>one of ours</option>
              {PRESETS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <div className="tool__history">
            <button type="button" className="button button--quiet" disabled={!state.past.length} onClick={() => send({ type: 'undo' })}>Undo</button>
            <button type="button" className="button button--quiet" disabled={!state.future.length} onClick={() => send({ type: 'redo' })}>Redo</button>
          </div>
        </div>

        <div className="tool__stage">
          <YokeCanvas design={design} plan={plan} view={view} label={describe(design, plan, view)} />
          <fieldset className="toggle">
            <legend className="sr-only">View</legend>
            {[['above', 'From above'], ['front', 'On the jumper']].map(([id, label]) => (
              <label key={id}><input type="radio" name="view" checked={view === id} onChange={() => setView(id)} /><span>{label}</span></label>
            ))}
          </fieldset>
        </div>

        <Bands design={design} plan={plan} selected={selected} checks={checks} send={send} />
        <section className="panel fit" aria-labelledby="fit-title">
          <h2 id="fit-title">Size and tension</h2>
          <label className="field">
            <span>Finished chest</span>
            <select value={design.size} onChange={(e) => send({ type: 'set', values: { size: Number(e.target.value) } })}>
              {SIZES.map((s) => <option key={s.id} value={s.id}>{s.chest} cm</option>)}
            </select>
          </label>
          <div className="fit__tension">
            <Slider label="Stitches in 10 cm" value={design.stitches} min={TENSION.minStitches} max={TENSION.maxStitches} onChange={(stitches) => send({ type: 'set', values: { stitches } })} />
            <Slider label="Rounds in 10 cm" value={design.rounds} min={TENSION.minRounds} max={TENSION.maxRounds} onChange={(rounds) => send({ type: 'set', values: { rounds } })} />
          </div>
          <p className="hint">Not sure? <a href="#/tension">Measure a swatch first</a>.</p>
          <ShadePicker legend="Body and sleeves" value={design.main} onChange={(main) => send({ type: 'set', values: { main } })} />
        </section>

        <section className="panel sums" aria-labelledby="sums-title">
          <h2 id="sums-title">The sums</h2>
          <p className="sums__total"><CountUp to={plan.total} duration={0.4} /> <span>stitches in this yoke</span></p>
          <Room plan={plan} />
          <h3>Worth knowing</h3>
          {checks.length === 0
            ? <p>Nothing to worry about. Every repeat fits, no strand is too long and the colours stand apart.</p>
            : <ul className="checks">{checks.map((c) => <li key={`${c.id}${c.band}`} className={`checks__${c.level}`}><strong>{c.level === 'stop' ? 'Fix this:' : 'Note:'}</strong> {c.text}</li>)}</ul>}
        </section>

        <section className="panel kit" aria-labelledby="kit-title">
          <h2 id="kit-title">Wool for the whole jumper</h2>
          <table>
            <thead><tr><th scope="col">Shade</th><th scope="col">Metres</th><th scope="col">Balls</th></tr></thead>
            <tbody>
              {yarn.map((y) => (
                <tr key={y.id}>
                  <th scope="row"><span className="dot" style={{ background: shade(y.id).hex }} />{shade(y.id).name}</th>
                  <td>{y.metres.toLocaleString('en-GB')}</td><td>{y.balls}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="kit__price"><strong>{pounds(price)}</strong> for {balls} balls and your pattern</p>
          <div className="kit__actions">
            <button
              type="button" className="button" aria-disabled={blocked}
              onClick={() => {
                if (blocked) {
                  say(design.bands.length ? 'This yoke can’t be knitted yet. See “Fix this” under The sums.' : 'Add at least one band first.')
                  return
                }
                addKit(buildHash('/design', encode(design)), name, yarn)
                say('Kit added to your basket.')
              }}
            >
              Add kit to basket
            </button>
            <button type="button" className="button button--quiet" onClick={copy}>Copy link</button>
          </div>
          <p className="status" role="status">{message}</p>
        </section>
      </div>
      <Pattern design={design} plan={plan} name={name} />
    </>
  )
}

function describe(design, plan, view) {
  const bands = plan.bands.map((b) => `${b.motif.name} in ${shade(design.bands[b.index].colour).name} on ${shade(design.bands[b.index].ground).name}`)
  const where = view === 'front' ? 'The jumper from the front' : 'The yoke from above'
  return `${where}, in ${shade(design.main).name}. ${bands.length ? `From chest to neck: ${bands.join(', ')}.` : 'No patterned bands yet.'}`
}

function Slider({ label, value, min, max, onChange }) {
  return (
    <label className="field">
      <span>{label}: {value}</span>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  )
}

/** How much of the yoke's height is spoken for. */
function Room({ plan }) {
  const wanted = plan.bands.length ? plan.bands.at(-1).end : 0
  const left = plan.rounds - wanted
  return (
    <div className="room">
      <div className="room__bar" aria-hidden="true">
        {plan.bands.map((b) => <span key={b.index} style={{ left: `${((b.start - 1) / plan.rounds) * 100}%`, width: `${(b.motif.height / plan.rounds) * 100}%` }} />)}
      </div>
      <p>{left >= 0 ? `${wanted} of ${plan.rounds} rounds used, ${left} left for the neck.` : `${wanted} rounds wanted, ${plan.rounds} available.`}</p>
    </div>
  )
}

function Bands({ design, plan, selected, checks, send }) {
  const band = design.bands[selected]
  const m = band && resolveMotif(band.motif)
  const list = useRef(null)
  const refocus = (index) => requestAnimationFrame(() => list.current?.querySelector(`[data-band="${index}"]`)?.focus())

  return (
    <section className="panel bands" aria-labelledby="bands-title">
      <h2 id="bands-title">Bands, neck to chest</h2>
      <ol ref={list} className="bands__list" reversed>
        {plan.bands.map((b) => {
          const own = design.bands[b.index]
          const n = b.index + 1
          return (
            <li key={b.index} className={b.index === selected ? 'is-selected' : undefined}>
              <button type="button" className="bands__pick" data-band={b.index} aria-pressed={b.index === selected} onClick={() => send({ type: 'select', index: b.index })}>
                <MiniChart rows={b.motif.rows} ground={shade(own.ground).hex} colour={shade(own.colour).hex} centre={shade(own.centre).hex} />
                <span>
                  <strong>{n}. {b.motif.name}</strong>
                  <small>{b.repeats} repeats of {b.motif.width}, {b.stitches} stitches</small>
                  {checks.some((c) => c.level === 'stop' && c.band === b.index) && <small className="bands__stop">Needs fixing</small>}
                </span>
              </button>
              <span className="bands__moves">
                <button type="button" aria-label={`Move band ${n} towards the neck`} disabled={b.index === plan.bands.length - 1} onClick={() => { send({ type: 'move', index: b.index, by: 1 }); refocus(b.index + 1) }}><Arrow /></button>
                <button type="button" aria-label={`Move band ${n} towards the chest`} disabled={b.index === 0} onClick={() => { send({ type: 'move', index: b.index, by: -1 }); refocus(b.index - 1) }}><Arrow down /></button>
                <button type="button" aria-label={`Remove band ${n}`} onClick={() => { send({ type: 'remove', index: b.index }); refocus(Math.max(0, b.index - 1)) }}><Cross /></button>
              </span>
            </li>
          )
        }).reverse()}
      </ol>
      {design.bands.length === 0 && <p>No bands yet. Add one and it starts just above the underarms.</p>}
      {design.bands.length < MAX_BANDS
        ? <button type="button" className="button button--quiet" onClick={() => send({ type: 'add', motif: 'seed' })}>Add a band at the neck</button>
        : <p className="hint">Eight bands is the most a yoke can hold.</p>}

      {band && (
        <div className="band-editor">
          <h3>Band {selected + 1}: {m.name}</h3>
          <fieldset className="motifs">
            <legend>Motif</legend>
            <div className="motifs__row">
              {MOTIFS.map((option) => (
                <label key={option.id} title={option.name}>
                  <input type="radio" name="motif" checked={option.id === band.motif} onChange={() => send({ type: 'band', values: { motif: option.id } })} />
                  <MiniChart rows={option.rows} />
                  <span className="sr-only">{option.name}, {option.width} stitches by {option.height} rounds</span>
                </label>
              ))}
            </div>
          </fieldset>
          {m.custom
            ? <ChartEditor rows={m.rows} band={band} onChange={(rows, merge) => send({ type: 'chart', rows, merge })} />
            : <button type="button" className="button button--quiet" onClick={() => send({ type: 'chart', rows: m.rows })}>Redraw this motif</button>}
          <ShadePicker legend="Ground" value={band.ground} onChange={(ground) => send({ type: 'band', values: { ground } })} />
          <ShadePicker legend="Pattern" value={band.colour} onChange={(colour) => send({ type: 'band', values: { colour } })} />
          <ShadePicker legend="Pattern, middle rounds" value={band.centre} onChange={(centre) => send({ type: 'band', values: { centre } })} />
        </div>
      )}
    </section>
  )
}

const Arrow = ({ down }) => <svg viewBox="0 0 16 16" aria-hidden="true"><path d={down ? 'M3 6l5 5 5-5' : 'M3 10l5-5 5 5'} /></svg>
const Cross = () => <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" /></svg>
