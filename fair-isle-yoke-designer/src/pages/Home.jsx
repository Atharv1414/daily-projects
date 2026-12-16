import { useMemo, useState } from 'react'
import CountUp from '../components/bits/CountUp.jsx'
import FadeContent from '../components/bits/FadeContent.jsx'
import KnitBand from '../components/KnitBand.jsx'
import YokeCanvas from '../components/YokeCanvas.jsx'
import { encode, PRESETS } from '../lib/design.js'
import { buildHash } from '../lib/router.js'
import { SHADES } from '../lib/yarn.js'
import { planYoke, size, yarnNeeded } from '../lib/yoke.js'

export default function Home() {
  const [chosen, setChosen] = useState(PRESETS[0])
  const { plan, balls } = useMemo(() => {
    const p = planYoke(chosen.design)
    return { plan: p, balls: yarnNeeded(chosen.design, p).reduce((n, y) => n + y.balls, 0) }
  }, [chosen])
  const open = buildHash('/design', encode(chosen.design))

  return (
    <>
      <section className="hero">
        <div className="hero__words">
          <h1 tabIndex={-1}>Knit a yoke nobody else has</h1>
          <p className="hero__lead">
            This is a jumper seen from above, with every stitch drawn. Change the bands, the colours or the charts and we work out
            the stitch counts, the decreases and the wool.
          </p>
          <p><a className="button" href={open}>Make it yours</a></p>
          <fieldset className="hero__pick">
            <legend>Start from one of ours</legend>
            {PRESETS.map((p) => (
              <label key={p.id}>
                <input type="radio" name="preset" checked={p === chosen} onChange={() => setChosen(p)} />
                <span><strong>{p.name}</strong> {p.blurb}</span>
              </label>
            ))}
          </fieldset>
        </div>
        <div className="hero__yoke">
          <YokeCanvas design={chosen.design} plan={plan} label={`${chosen.name}: a round Fair Isle yoke seen from above, with ${plan.bands.length} patterned bands`} />
        </div>
      </section>

      <section className="facts" aria-label={`${chosen.name} in numbers`}>
        <p><CountUp to={plan.total} className="facts__figure" /> stitches in the {chosen.name} yoke, to fit a {size(chosen.design.size).chest} cm chest</p>
        <p><CountUp to={plan.rounds} className="facts__figure" /> rounds from the underarm to the neck</p>
        <p><CountUp to={balls} className="facts__figure" /> balls of wool for the whole jumper, with a tenth to spare</p>
      </section>

      <FadeContent as="section" className="split">
        <h2>The sums are the hard part</h2>
        <div className="split__body">
          <p>
            A round yoke narrows from about 380 stitches to 118. Every band has to divide exactly into the stitches you have at that
            height, or the last star comes out as half a star. Change one motif and everything above it moves.
          </p>
          <p>
            So people knit the same few yokes from the same few books. Our designer does the dividing. It gives each band the stitch
            count nearest to the shape of your shoulders that its motif fits, and writes the decrease round to get there.
          </p>
          <p>It also tells you what a good yarn shop would: where a strand is too long to leave loose, and which two shades will blur together.</p>
        </div>
      </FadeContent>

      <section className="strip" aria-labelledby="strip-title">
        <div className="strip__head">
          <h2 id="strip-title">Eighteen shades, one weight</h2>
          <p>Five straight from the sheep and thirteen from the dye pots. <a href="#/yarn">See the yarn</a></p>
        </div>
        <ul className="strip__shades">
          {SHADES.map((s) => <li key={s.id} style={{ background: s.hex }}><span className="sr-only">{s.name}</span></li>)}
        </ul>
      </section>

      <FadeContent as="section" className="split">
        <h2>The shed</h2>
        <div className="split__body">
          <p>
            We are five people in an old net store at the end of the North Pier. Inga buys fleece from eleven crofts and knows most of
            the sheep. The wool is spun two streets away, then comes back to us to be dyed on Mondays.
          </p>
          <p>The boats on the pier are called sixerns, after their six oars. One of them is in the pattern above.</p>
          <p><a href="#/visit">Come and see us</a></p>
        </div>
      </FadeContent>
      <KnitBand motif="boat" ground="squall" colour="fleece" />
    </>
  )
}
