import PlanDrawing from '../components/PlanDrawing.jsx'
import NestingStrip from '../components/NestingStrip.jsx'
import { DEFAULT_DESIGN } from '../lib/designUrl.js'
import { price } from '../lib/engine.js'
import { poundsWhole } from '../lib/format.js'
import { Link } from '../router.jsx'

const fits = { ...DEFAULT_DESIGN, shape: 'straight', runs: [{ length: 2960, depth: 620 }], cutouts: [] }
const spills = { ...fits, runs: [{ length: 2990, depth: 620 }] }

export default function Home() {
  const a = price(fits)
  const b = price(spills)
  return (
    <div className="home">
      <section className="hero">
        <div className="hero__text">
          <p className="eyebrow">Solid timber worktops · Sheffield</p>
          <h1>Draw it. We cut it from the board up.</h1>
          <p className="lede">
            Ashgrove Joinery makes oak, walnut, iroko and beech worktops to your measurements. Draw your kitchen in a minute,
            see exactly how it comes out of our boards, and book a week at the bench.
          </p>
          <p className="hero__actions">
            <Link className="button" to="/design">
              Design your worktop
            </Link>
            <Link className="link-arrow" to="/timbers">
              Compare the timbers
            </Link>
          </p>
        </div>
        <div className="hero__drawing board__sheet">
          <PlanDrawing design={DEFAULT_DESIGN} title="Example L-shaped oak worktop" />
        </div>
      </section>

      <section className="steps" aria-labelledby="steps-title">
        <h2 id="steps-title">How it works</h2>
        <ol>
          <li>
            <h3>Draw</h3>
            <p>Straight, L or U. Put in your wall lengths, the sink and the hob. We check it is makeable as you type.</p>
          </li>
          <li>
            <h3>Nest</h3>
            <p>We lay your pieces on the 3 m and 4 m boards we buy, so you see the offcut and why the price is what it is.</p>
          </li>
          <li>
            <h3>Book</h3>
            <p>Save the quote, change it as often as you like, then pick a week from the workshop diary. We do the rest.</p>
          </li>
        </ol>
      </section>

      <section className="explainer" aria-labelledby="why-title">
        <h2 id="why-title">Why 30 mm can cost {poundsWhole(b.total_pence - a.total_pence)}</h2>
        <p>
          Our boards come in 3,000 and 4,000 mm lengths, and we trim 10 mm off each end to get a clean square edge. A
          2,960 mm worktop fits a 3,000 mm board. At 2,990 mm it no longer does, so you pay for a 4,000 mm board and we keep
          the offcut for chopping boards. Other suppliers price by area and hide this; we would rather show you.
        </p>
        <div className="explainer__pair">
          <div>
            <h3>2,960 mm · {poundsWhole(a.total_pence)}</h3>
            <NestingStrip nesting={a.nesting} timber="oak" />
          </div>
          <div>
            <h3>2,990 mm · {poundsWhole(b.total_pence)}</h3>
            <NestingStrip nesting={b.nesting} timber="oak" />
          </div>
        </div>
      </section>
    </div>
  )
}
