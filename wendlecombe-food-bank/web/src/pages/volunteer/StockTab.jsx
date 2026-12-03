import { paths, useResource } from '../../api.js'
import { ErrorNote, Loading } from '../../components/Layout.jsx'
import { formatDate } from '../../lib/format.js'
import { setSearchParam, useSearchParam } from '../../router.jsx'

const WINDOWS = [
  ['7', 'Next 7 days'],
  ['30', 'Next 30 days'],
  ['', 'Everything usable'],
]

export default function StockTab({ session }) {
  const category = useSearchParam('category') ?? ''
  const within = useSearchParam('within') ?? '30'
  const page = Math.max(1, Number(useSearchParam('page') ?? 1) || 1)
  const catalogue = useResource(paths.catalogue())
  const stock = useResource(
    paths.stock({ category: category || undefined, expiringWithin: within === '' ? undefined : within, page }),
    session.token,
  )
  const pages = stock.data ? Math.max(1, Math.ceil(stock.data.total / stock.data.page_size)) : 1
  const setFilter = (name, value) => {
    setSearchParam('page', null)
    setSearchParam(name, value)
  }
  return (
    <section aria-labelledby="stock-heading">
      <h2 id="stock-heading">Use these first</h2>
      <div className="filters">
        <div className="field">
          <label htmlFor="category">Category</label>
          <select id="category" value={category} onChange={(e) => setFilter('category', e.target.value)}>
            <option value="">All categories</option>
            {(catalogue.data?.categories ?? []).map((c) => (
              <option key={c.category} value={c.category}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="within">Usable until</label>
          <select id="within" value={within} onChange={(e) => setFilter('within', e.target.value)}>
            {WINDOWS.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>
      {stock.status === 'loading' && <Loading />}
      {stock.status === 'error' && <ErrorNote error={stock.error} onRetry={stock.reload} />}
      {stock.data && stock.data.items.length === 0 && <p>Nothing matches. Everything here is comfortably in date.</p>}
      {stock.data && stock.data.items.length > 0 && (
        <>
          <div className="table-scroll">
            <table className="stock">
              <caption className="visually-hidden">Batches in date order</caption>
              <thead>
                <tr>
                  <th scope="col">Batch</th>
                  <th scope="col">Item</th>
                  <th scope="col">Left</th>
                  <th scope="col">Best before</th>
                  <th scope="col">Usable for</th>
                </tr>
              </thead>
              <tbody>
                {stock.data.items.map((b) => (
                  <tr key={b.id} className={b.days_left <= 7 ? 'stock__soon' : undefined}>
                    <td>{b.id}</td>
                    <td>{b.name}</td>
                    <td>{b.quantity}</td>
                    <td>{formatDate(b.best_before)}</td>
                    <td>{b.days_left === 0 ? 'Today only' : `${b.days_left} days`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <nav className="pager" aria-label="Stock pages">
            <button type="button" className="button button--quiet" disabled={page <= 1} onClick={() => setSearchParam('page', page - 1 > 1 ? page - 1 : null)}>
              Previous
            </button>
            <span>
              Page {page} of {pages} ({stock.data.total} batches)
            </span>
            <button type="button" className="button button--quiet" disabled={page >= pages} onClick={() => setSearchParam('page', page + 1)}>
              Next
            </button>
          </nav>
        </>
      )}
    </section>
  )
}
