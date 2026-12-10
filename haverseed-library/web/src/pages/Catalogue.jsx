import { useResource } from '../api.js'
import { Loading, Page, Problem } from '../components/Layout.jsx'
import Packet from '../components/Packet.jsx'
import { applyFilters, cropCounts, readFilters } from '../lib/filters.js'
import { MONTHS } from '../lib/months.js'
import { navigate, setSearchParam, useLocation } from '../router.jsx'

export default function Catalogue() {
  const { data, error, reload } = useResource('/varieties')
  const { search } = useLocation()
  const filters = readFilters(search)
  const shown = data ? applyFilters(data, filters) : []
  const filtered = Object.values(filters).some(Boolean)
  return (
    <Page title="The seed cabinet" lede="Six packets a season with a library card. There is nothing to pay.">
      {error && <Problem error={error} onRetry={reload} />}
      {!data && !error && <Loading label="Opening the drawers" />}
      {data && (
        <>
          <form className="filters" role="search" onSubmit={(e) => e.preventDefault()}>
            <div className="filters__row">
              <div className="field">
                <label htmlFor="q">Search</label>
                <input id="q" type="search" value={filters.q} onChange={(e) => setSearchParam('q', e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="sow">Sow in</label>
                <select id="sow" value={filters.sow || ''} onChange={(e) => setSearchParam('sow', e.target.value)}>
                  <option value="">Any month</option>
                  {MONTHS.map((m, i) => (
                    <option key={m} value={i + 1}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
              <label className="choice">
                <input type="checkbox" checked={filters.easy} onChange={(e) => setSearchParam('easy', e.target.checked ? '1' : '')} />
                Easy to save
              </label>
              <label className="choice">
                <input type="checkbox" checked={filters.risk} onChange={(e) => setSearchParam('risk', e.target.checked ? '1' : '')} />
                Needs growers
              </label>
            </div>
            <div className="chips" role="group" aria-label="Crop">
              {cropCounts(data, filters).map(([crop, count]) => (
                <button
                  key={crop}
                  type="button"
                  className="chip"
                  aria-pressed={filters.crop === crop}
                  onClick={() => setSearchParam('crop', filters.crop === crop ? '' : crop)}
                >
                  {crop} <span>{count}</span>
                </button>
              ))}
            </div>
          </form>
          <p className="results" role="status">
            {shown.length === 1 ? '1 variety' : `${shown.length} varieties`}
            {filtered && (
              <button type="button" className="link" onClick={() => navigate('/seeds', { replace: true })}>
                Clear filters
              </button>
            )}
          </p>
          {shown.length === 0 ? (
            <p className="empty">Nothing in the cabinet matches all of that. Try another month, or clear the filters.</p>
          ) : (
            <div className="packets">
              {shown.map((v) => (
                <Packet key={v.slug} variety={v} />
              ))}
            </div>
          )}
        </>
      )}
    </Page>
  )
}
