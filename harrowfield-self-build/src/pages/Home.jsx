import { Masterplan } from '../components/Masterplan.jsx'
import { PLOTS } from '../data/plots.js'
import { SITE } from '../data/site.js'
import { formatGbp } from '../lib/costs.js'

const STEPS = [
  ['Choose a plot', 'Every plot is serviced: water, power, fibre and drainage reach the boundary, and the lane is adopted.'],
  ['Pick a pattern', 'Four house designs already fit the design code, so planning is a short reserved-matters application, not a gamble.'],
  ['Check the sun', 'See where shadows fall on your terrace in March, June and December before you commit.'],
  ['Build your way', 'Hire one builder, project-manage trades, or do the second fix yourself. The CLT workshop lends tools.'],
]

const TIMELINE = [
  ['Oct 2026', 'Lane, drainage and services complete'],
  ['Now', 'Plots on sale; reservations need a £2,000 refundable deposit'],
  ['Spring 2027', 'First foundations'],
  ['2028', 'Orchard and workshop handed to residents'],
]

export default function Home() {
  const cheapest = Math.min(...PLOTS.filter((p) => p.status === 'available').map((p) => p.price))
  return (
    <div className="home">
      <section className="hero">
        <div className="hero__text">
          <p className="eyebrow mono">Sheet 01 · Overview</p>
          <h1 tabIndex={-1}>Fourteen plots on the edge of {SITE.town}. The house is up to you.</h1>
          <p className="lede">Harrowfield Lane is a community-led self-build site. Buy a serviced plot, choose from a pattern book that already meets the design code, and see the sun on your garden before you sign.</p>
          <p className="hero__actions">
            <a className="button" href="#/plots?status=available">See available plots</a>
            <a className="button button--quiet" href="#/plots/12?d=longhouse&b=3&day=80&t=780">Try the sun study</a>
          </p>
        </div>
        <Masterplan compact onSelect={(id) => { window.location.hash = `#/plots/${id}` }} />
      </section>

      <dl className="figures mono" aria-label="Key figures">
        <div><dt>Plots</dt><dd>14</dd></div>
        <div><dt>Serviced plots from</dt><dd>{formatGbp(cheapest)}</dd></div>
        <div><dt>Gardens</dt><dd>33–44 m deep</dd></div>
        <div><dt>Town centre</dt><dd>12 min walk</dd></div>
      </dl>

      <section className="steps" aria-labelledby="how">
        <h2 id="how">How it works</h2>
        <ol>
          {STEPS.map(([title, text], i) => (
            <li key={title}><span className="mono steps__no">{String(i + 1).padStart(2, '0')}</span><h3>{title}</h3><p>{text}</p></li>
          ))}
        </ol>
      </section>

      <section className="code" aria-labelledby="code">
        <div>
          <h2 id="code">The design code, on one sheet</h2>
          <p>Seven rules keep the lane looking like one place while leaving the inside of every house to its owner. Any design that meets them, not just the pattern book, can be approved.</p>
        </div>
        <table className="code__table">
          <caption className="visually-hidden">Design code rules</caption>
          <tbody>
            {SITE.designCode.map((r) => <tr key={r.rule}><th scope="row">{r.rule}</th><td>{r.value}</td></tr>)}
          </tbody>
        </table>
      </section>

      <section className="timeline" aria-labelledby="when">
        <h2 id="when">Timeline</h2>
        <ol>
          {TIMELINE.map(([when, what]) => <li key={when}><span className="mono">{when}</span> {what}</li>)}
        </ol>
      </section>
    </div>
  )
}
