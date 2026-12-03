import { paths, useResource } from '../api.js'
import Shelf from '../components/Shelf.jsx'
import { ErrorNote, Loading, Page } from '../components/Layout.jsx'
import { STATUS_TEXT, coverText, formatDate, formatKg, formatNumber, formatPercent } from '../lib/format.js'
import { Link } from '../router.jsx'

function Needs({ needs }) {
  if (needs.length === 0) {
    return <p className="needs__empty">Every shelf has at least a week of stock. Thank you, Wendlecombe.</p>
  }
  return (
    <ol className="needs">
      {needs.map((n) => (
        <li key={n.category} className={`needs__item needs__item--${n.status}`}>
          <span className="needs__name">{n.label}</span>
          <span className="needs__hint">{n.hint}</span>
          <span className="needs__cover">
            {STATUS_TEXT[n.status]}: {coverText(n.days_of_cover)}
          </span>
        </li>
      ))}
    </ol>
  )
}

function Totals({ stats }) {
  const t = stats.totals
  const facts = [
    [formatNumber(t.parcels), 'emergency parcels in 12 weeks'],
    [formatNumber(t.people), 'people fed for three days each'],
    [formatKg(t.donated_kg), 'of food given by Wendlecombe'],
    [formatPercent(t.waste_rate), 'of it went past its date'],
  ]
  return (
    <dl className="facts">
      {facts.map(([value, label]) => (
        <div key={label} className="facts__item">
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function Home() {
  const shelf = useResource(paths.shelf())
  const stats = useResource(paths.stats())
  return (
    <Page
      className="home"
      docTitle="Home"
      kicker="Wendlecombe Food Bank"
      title="Nobody in Wendlecombe should have to choose between heating and eating."
      lede="We give three days of emergency food to local households referred by a GP, school, council or advice service. This is our shelf today, counted from what came in and what went out."
    >
      <section className="home__shelf" aria-labelledby="shelf-heading">
        <div className="section-head">
          <h2 id="shelf-heading">On the shelves today</h2>
          {shelf.data && <p className="section-head__meta">Counted {formatDate(shelf.data.as_of)}</p>}
        </div>
        {shelf.status === 'loading' && <Loading label="Counting the shelves" />}
        {shelf.status === 'error' && <ErrorNote error={shelf.error} onRetry={shelf.reload} />}
        {shelf.data && <Shelf categories={shelf.data.categories} />}
        <p className="footnote">
          A full compartment means four weeks of stock or more at the rate parcels used it over the last 28 days.
        </p>
      </section>

      <section className="home__needs panel panel--ticket" aria-labelledby="needs-heading">
        <h2 id="needs-heading">What we need this week</h2>
        {shelf.data && <Needs needs={shelf.data.needs} />}
        <Link to="/give" className="button">
          Make a shopping list
        </Link>
      </section>

      <section className="home__help" aria-labelledby="help-heading">
        <h2 id="help-heading">Need food now?</h2>
        <p>
          Ask anyone who supports you (your GP surgery, your child&apos;s school, Citizens Advice, the council or the
          Jobcentre) for a food bank voucher. Bring the code to Mill Lane on any opening day. You will not be judged and
          you do not need to explain.
        </p>
        <Link to="/help" className="button button--quiet">
          How referrals work
        </Link>
      </section>

      <section className="home__impact" aria-labelledby="impact-heading">
        <h2 id="impact-heading">The last twelve weeks</h2>
        {stats.status === 'error' && <ErrorNote error={stats.error} onRetry={stats.reload} />}
        {stats.data && <Totals stats={stats.data} />}
        <Link to="/impact" className="text-link">
          See the week-by-week figures
        </Link>
      </section>
    </Page>
  )
}
