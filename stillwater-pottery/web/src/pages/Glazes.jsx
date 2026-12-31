import GlazeMatrix from '../components/GlazeMatrix.jsx'
import { cones } from '../lib/firing.js'
import { glazesById, glazesForCone, predictLayer, VERDICT_LABEL } from '../lib/glazes.js'

export default function Glazes({ cone, under, over, onChange }) {
  const available = glazesForCone(cone)
  const selected =
    under && over && glazesById[under] && glazesById[over] ? { under, over } : null
  const prediction = selected
    ? predictLayer(glazesById[selected.under], glazesById[selected.over], cone)
    : null

  return (
    <div className="wrap">
      <h1>Glaze library</h1>
      <p className="lede">
        {available.length} glazes are rated for cone {cone}. The wall shows every one poured over
        every other: pick a tile to see what the overlap is likely to do, and whether it belongs on
        something you will eat from.
      </p>

      <label className="field" htmlFor="glaze-cone" style={{ maxWidth: '22rem' }}>
        <span>Firing to</span>
        <select
          id="glaze-cone"
          value={cone}
          onChange={(event) => onChange({ cone: event.target.value, under: null, over: null })}
        >
          {cones.map((entry) => (
            <option key={entry.cone} value={entry.cone}>
              Cone {entry.cone} ({entry.temperature_c} °C) — {glazesForCone(entry.cone).length} glazes
            </option>
          ))}
        </select>
      </label>

      <ul className="chips" aria-label="What the marks on the wall mean">
        <li className="chip chip--good">plain tile — safe pair</li>
        <li className="chip chip--watch">! — worth a test tile first</li>
        <li className="chip chip--no">× — not at this cone</li>
      </ul>

      {available.length === 0 ? (
        <p className="panel">
          Nothing in the library is rated for cone {cone}. The studio only stocks glazes for the
          firings it actually runs — try cone 06, 6 or 9.
        </p>
      ) : (
        <GlazeMatrix
          glazes={available}
          cone={cone}
          selected={selected}
          onSelect={({ under: u, over: o }) => onChange({ cone, under: u, over: o })}
        />
      )}

      {prediction && (
        <section className="glaze-detail" aria-live="polite">
          <div className="swatch" style={{ background: prediction.colour }} aria-hidden="true" />
          <div>
            <h2>
              {glazesById[prediction.over].name} over {glazesById[prediction.under].name}
            </h2>
            <ul className="chips">
              <li className={`chip chip--${prediction.verdict}`}>{VERDICT_LABEL[prediction.verdict]}</li>
              <li className="chip">{prediction.finish} finish</li>
              <li className="chip">run risk {Math.round(prediction.runRisk * 100)}%</li>
              <li className="chip">crawl risk {Math.round(prediction.crawlRisk * 100)}%</li>
            </ul>
            <ul>
              {prediction.notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
            <p className="field__hint">
              {glazesById[prediction.under].notes} {glazesById[prediction.over].notes}
            </p>
          </div>
        </section>
      )}

      <section aria-labelledby="single-glazes" style={{ marginTop: '2.5rem' }}>
        <h2 id="single-glazes">On their own</h2>
        <div className="diary">
          {available.map((glaze) => (
            <article key={glaze.id} className="panel firing">
              <div
                className="swatch"
                style={{ background: glaze.colour, height: '4rem' }}
                aria-hidden="true"
              />
              <h3>{glaze.name}</h3>
              <p className="firing__when">
                {glaze.finish} · cone {glaze.cones.join(', ')} ·{' '}
                {glaze.food_safe ? 'food safe' : 'decorative only'}
              </p>
              <p>{glaze.notes}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  )
}
