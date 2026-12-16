import { shade } from '../lib/yarn.js'
import { size } from '../lib/yoke.js'
import MiniChart from './MiniChart.jsx'

/** The written pattern. It prints on its own, without the rest of the page. */
export default function Pattern({ design, plan, name }) {
  const s = size(design.size)
  const called = (id) => shade(id).name
  return (
    <section className="pattern" aria-labelledby="pattern-title">
      <div className="pattern__head">
        <h2 id="pattern-title">{name}: the pattern</h2>
        <button type="button" className="button button--quiet" onClick={() => window.print()}>Print the pattern</button>
      </div>
      <p>
        To fit a {s.chest} cm finished chest at {design.stitches} stitches and {design.rounds} rounds to 10 cm. Knit the body
        to {s.body} cm and the sleeves to {s.sleeve} cm in {called(design.main)}, then join them on one needle with {plan.base} stitches.
      </p>
      <ol className="pattern__steps">
        <li>
          <span className="pattern__rounds">Rounds 1 and 2</span>
          <div><p>Knit in {called(design.main)}.{plan.bands[0]?.decrease > 0 && ` In round 2: ${plan.bands[0].instruction}`}</p></div>
        </li>
        {plan.bands.filter((b) => b.fits).map((b, i, all) => {
          const own = design.bands[b.index]
          const next = all[i + 1]
          return (
            <li key={b.index}>
              <span className="pattern__rounds">{b.start === b.end ? `Round ${b.start}` : `Rounds ${b.start} to ${b.end}`}</span>
              <div>
                <p><strong>{b.motif.name}.</strong> {b.stitches} stitches, {b.repeats} repeats of {b.motif.width}. Ground {called(own.ground)}, pattern {called(own.colour)}{own.centre !== own.colour && `, middle rounds ${called(own.centre)}`}.</p>
                <MiniChart rows={b.motif.rows} ground={shade(own.ground).hex} colour={shade(own.colour).hex} centre={shade(own.centre).hex} />
                <p>
                  Knit 2 rounds in {called(own.ground)}.
                  {next && (next.decrease > 0 ? ` In the second: ${next.instruction} ${next.stitches} stitches left.` : ' No decreases.')}
                </p>
              </div>
            </li>
          )
        })}
        {plan.free > 0 && (
          <li>
            <span className="pattern__rounds">To round {plan.rounds}</span>
            <div>
              <p>Knit in {called(design.main)}{plan.finish.length > 0 && ', decreasing for the neck as follows'}.</p>
              {plan.finish.length > 0 && <ul>{plan.finish.map((f) => <li key={f.round}>Round {f.round}: {f.instruction} {f.to} stitches left.</li>)}</ul>}
            </div>
          </li>
        )}
        <li><span className="pattern__rounds">Neck</span><div><p>Rib 6 rounds (k1, p1) and cast off loosely. Graft the underarms.</p></div></li>
      </ol>
    </section>
  )
}
