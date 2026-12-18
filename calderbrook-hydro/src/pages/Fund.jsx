import SpotlightCard from '../components/bits/SpotlightCard.jsx'
import { FundBars } from '../components/Charts.jsx'
import { CATEGORIES, GRANTS, YEARS, filterGrants, totalsByYear } from '../lib/fund.js'
import { records } from '../lib/records.js'
import { go, setQuery } from '../lib/router.js'
import { gbp } from '../lib/shares.js'

export default function Fund({ query }) {
  const r = records()
  const category = CATEGORIES[query.category] ? query.category : ''
  const year = YEARS.includes(Number(query.year)) ? query.year : ''
  const q = query.q ?? ''
  const shown = filterGrants(GRANTS, { category, year, q })
  const set = (patch) => setQuery('/fund', { category, year, q, ...patch })
  const total = shown.reduce((s, g) => s + g.amount, 0)

  return (
    <>
      <header className="page-head">
        <p className="eyebrow">Community fund</p>
        <h1>Where the river’s money goes</h1>
        <p className="lead">
          Thirty pence of every pound the screw earns goes into the fund. A panel of five members, including two
          under 25, decides the grants each spring. Since the first full year we have paid in {gbp(r.fundIn)} and
          granted {gbp(r.granted)}; the rest is held so a dry year never means no grants.
        </p>
      </header>

      <section className="split" aria-labelledby="bars-title">
        <div>
          <h2 id="bars-title" className="section-title">Grants by year</h2>
          <p>Warm homes have had more than any other kind of grant: £25,700 since 2020, most of it after the energy price rises of 2022.</p>
        </div>
        <FundBars rows={totalsByYear(GRANTS)} />
      </section>

      <section aria-labelledby="grants-title">
        <h2 id="grants-title" className="section-title">Every grant</h2>
        <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
          <div className="field">
            <label className="field__label" htmlFor="f-category">Kind of grant</label>
            <select id="f-category" value={category} onChange={(e) => set({ category: e.target.value })}>
              <option value="">All kinds</option>
              {Object.entries(CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <div className="field">
            <label className="field__label" htmlFor="f-year">Year</label>
            <select id="f-year" value={year} onChange={(e) => set({ year: e.target.value })}>
              <option value="">All years</option>
              {YEARS.map((y) => <option key={y} value={y}>{y}</option>)}
            </select>
          </div>
          <div className="field">
            <label className="field__label" htmlFor="f-q">Search</label>
            <input id="f-q" type="search" value={q} placeholder="e.g. insulation" onChange={(e) => set({ q: e.target.value })} />
          </div>
        </form>
        <p className="filters__count" role="status">
          {shown.length === 0 ? 'No grants match.' : `${shown.length} ${shown.length === 1 ? 'grant' : 'grants'}, ${gbp(total)} in all`}
        </p>
        {shown.length === 0 ? (
          <div className="empty">
            <p>Nothing matches those filters. Try another year or kind of grant.</p>
            <button type="button" className="button" onClick={() => go('/fund')}>Show every grant</button>
          </div>
        ) : (
          <div className="cards cards--grants">
            {shown.map((g) => (
              <SpotlightCard as="article" key={g.id} className="card">
                <p className="card__meta">{CATEGORIES[g.category]} · {g.year}</p>
                <h3 className="card__title">{g.to}</h3>
                <p>{g.what}</p>
                <p className="card__amount">{gbp(g.amount)}</p>
              </SpotlightCard>
            ))}
          </div>
        )}
      </section>
    </>
  )
}
