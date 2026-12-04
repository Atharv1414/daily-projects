import { Masterplan } from '../components/Masterplan.jsx'
import { PLOTS } from '../data/plots.js'
import { STATUS_LABEL } from '../data/site.js'
import { formatGbp } from '../lib/costs.js'
import { buildHash } from '../lib/router.js'
import { useShortlist } from '../lib/shortlist.js'

const PRICE_CAPS = [100_000, 125_000, 150_000, 200_000]

/** Filters live in the address, so a filtered view can be shared or bookmarked. */
export function filterPlots(plots, query) {
  return plots.filter((p) =>
    (!query.status || query.status === 'all' || p.status === query.status)
    && (!query.garden || query.garden === 'any' || p.side === query.garden)
    && (!query.max || p.price <= Number(query.max)))
}

export default function Plots({ query }) {
  const shown = filterPlots(PLOTS, query)
  const visible = new Set(shown.map((p) => p.id))
  const { has } = useShortlist()
  const set = (patch) => { window.location.hash = buildHash('/plots', { ...query, ...patch }) }
  const open = (id) => { window.location.hash = `#/plots/${id}` }
  const available = PLOTS.filter((p) => p.status === 'available').length

  return (
    <section className="page">
      <header className="page__head">
        <h1 tabIndex={-1}>Plots</h1>
        <p className="lede">{available} of 14 plots are available. Gardens on the north side of the lane face north and cost less; south-side gardens face the meadow. Pick a plot on the plan or in the table to try houses on it.</p>
      </header>
      <form className="filters" onSubmit={(e) => e.preventDefault()} aria-label="Filter plots">
        <label>
          <span>Status</span>
          <select value={query.status ?? 'all'} onChange={(e) => set({ status: e.target.value })}>
            <option value="all">All plots</option>
            <option value="available">Available</option>
            <option value="reserved">Reserved</option>
            <option value="sold">Sold</option>
          </select>
        </label>
        <label>
          <span>Garden faces</span>
          <select value={query.garden ?? 'any'} onChange={(e) => set({ garden: e.target.value })}>
            <option value="any">Either way</option>
            <option value="south">South</option>
            <option value="north">North</option>
          </select>
        </label>
        <label>
          <span>Plot price up to</span>
          <select value={query.max ?? ''} onChange={(e) => set({ max: e.target.value })}>
            <option value="">Any price</option>
            {PRICE_CAPS.map((c) => <option key={c} value={c}>{formatGbp(c)}</option>)}
          </select>
        </label>
        <p className="filters__count mono" role="status">{shown.length} {shown.length === 1 ? 'plot' : 'plots'} shown</p>
      </form>

      <Masterplan visible={visible} onSelect={open} />

      {shown.length === 0 ? (
        <div className="empty">
          <p>No plots match these filters.</p>
          <a className="button button--quiet" href="#/plots">Clear filters</a>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="plots-table">
            <caption className="visually-hidden">Plots matching the filters</caption>
            <thead>
              <tr><th scope="col">Plot</th><th scope="col">Garden</th><th scope="col">Size</th><th scope="col">Price</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {shown.map((p) => (
                <tr key={p.id}>
                  <th scope="row"><a href={`#/plots/${p.id}`}>Plot {p.id}</a>{has(p.id) && <span className="saved mono"> · saved</span>}</th>
                  <td>{p.side === 'north' ? 'North' : 'South'}</td>
                  <td className="mono">{p.width} × {p.depth} m</td>
                  <td className="mono">{formatGbp(p.price)}</td>
                  <td><span className={`status status--${p.status}`}>{STATUS_LABEL[p.status]}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
