import { useState } from 'react'
import { encode, START } from '../lib/design.js'
import { buildHash } from '../lib/router.js'
import { measure, validate } from '../lib/swatch.js'
import { SIZES } from '../lib/yoke.js'

const FIELDS = [
  ['across', 'Width you measured, in cm'],
  ['stitches', 'Stitches in that width'],
  ['rounds', 'Rounds in the same height'],
]

export default function Tension() {
  const [values, setValues] = useState({ across: '10', stitches: '27', rounds: '33' })
  const [wanted, setWanted] = useState(26)
  const [sizeId, setSizeId] = useState(4)
  const errors = validate(values)
  const ok = Object.keys(errors).length === 0
  const result = ok && measure({ stitches: Number(values.stitches), rounds: Number(values.rounds), across: Number(values.across), wanted, sizeId })
  const cm = (n) => `${n.toFixed(1)} cm`

  return (
    <div className="page">
      <h1 tabIndex={-1}>Tension</h1>
      <p className="lead">One stitch too many in 10 cm is the difference between a jumper that fits and one that fits your sister.</p>
      <div className="tension">
        <form className="panel" onSubmit={(e) => e.preventDefault()} noValidate>
          <h2>Your swatch</h2>
          {FIELDS.map(([key, label]) => (
            <div key={key} className="field">
              <label htmlFor={key}>{label}</label>
              <input
                id={key} inputMode="decimal" value={values[key]} aria-invalid={Boolean(errors[key])} aria-describedby={errors[key] ? `${key}-error` : undefined}
                onChange={(e) => setValues({ ...values, [key]: e.target.value.trim() })}
              />
              {errors[key] && <p className="error" id={`${key}-error`}>{errors[key]}</p>}
            </div>
          ))}
          <div className="field">
            <label htmlFor="wanted">Stitches the pattern wants in 10 cm</label>
            <select id="wanted" value={wanted} onChange={(e) => setWanted(Number(e.target.value))}>
              {[22, 24, 26, 28, 30].map((n) => <option key={n}>{n}</option>)}
            </select>
          </div>
          <div className="field">
            <label htmlFor="size">Finished chest in the pattern</label>
            <select id="size" value={sizeId} onChange={(e) => setSizeId(Number(e.target.value))}>
              {SIZES.map((s) => <option key={s.id} value={s.id}>{s.chest} cm</option>)}
            </select>
          </div>
        </form>

        <section className="tension__result" aria-labelledby="result-title" aria-live="polite">
          <h2 id="result-title">What you would get</h2>
          {!ok ? <p>Fill in the swatch and the answer appears here.</p> : (
            <>
              <p className="tension__big">{cm(result.actual)}</p>
              <p>{Math.abs(result.off) < 0.5
                ? `A ${result.chest} cm chest, as planned.`
                : `${cm(Math.abs(result.off))} ${result.off < 0 ? 'smaller' : 'bigger'} than the ${result.chest} cm you planned.`}
              </p>
              <Tape planned={result.chest} actual={result.actual} />
              <p>Your tension is {result.per10.toFixed(1)} stitches and {result.rows10.toFixed(1)} rounds to 10 cm. {result.advice}</p>
              {result.usable
                ? <p><a className="button" href={buildHash('/design', { ...encode(START), s: sizeId, t: result.tension })}>Design at this tension</a></p>
                : <p>That is outside what this wool can do, so the designer can’t use it. Check that you counted stitches, not half stitches.</p>}
            </>
          )}
        </section>
      </div>

      <section className="split split--flush">
        <h2>How to swatch for a yoke</h2>
        <ol className="split__body steps">
          <li>Knit in the round, in pattern, with two colours. Flat swatches lie, because you purl looser than you knit.</li>
          <li>Cast on at least 40 stitches and knit 15 cm. The edges pull in, so you need a middle to measure.</li>
          <li>Wash it and let it dry flat. This wool grows about 3% in its first bath.</li>
          <li>Measure in three places. Use the middle number, not the one you like.</li>
        </ol>
      </section>
    </div>
  )
}

function Tape({ planned, actual }) {
  const scale = 100 / Math.max(planned, actual)
  return (
    <div className="tape" aria-hidden="true">
      <div><span style={{ width: `${planned * scale}%` }} />Planned</div>
      <div><span className="tape__actual" style={{ width: `${actual * scale}%` }} />Yours</div>
    </div>
  )
}
