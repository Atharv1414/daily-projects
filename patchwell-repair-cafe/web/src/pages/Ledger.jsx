import { useEffect, useRef, useState } from 'react'
import { useApi } from '../api.js'
import Status from '../components/Status.jsx'
import { OUTCOMES, plural, shortDate } from '../lib/words.js'
import { Link, navigate, useLocation } from '../router.jsx'

/** The address with some filters changed. Any change of filter goes back to page one. */
export function withFilters(search, changes) {
  const params = new URLSearchParams(search)
  if (!('page' in changes)) params.delete('page')
  for (const [name, value] of Object.entries(changes)) {
    if (value) params.set(name, value)
    else params.delete(name)
  }
  const query = params.toString()
  return `/ledger${query ? `?${query}` : ''}`
}

export default function Ledger() {
  const { search } = useLocation()
  const params = new URLSearchParams(search)
  const [item, part, outcome, q] = ['item', 'part', 'outcome', 'q'].map((name) => params.get(name) ?? '')
  const items = useApi('/items')
  const { data, error, loading, reload } = useApi(`/ledger${search}`)
  const [typed, setTyped] = useState(q)
  const sent = useRef(q) // the search this box last put in the address

  useEffect(() => {
    // The address changed without the box (a link, the back button): the address wins.
    if (q === sent.current) return
    sent.current = q
    setTyped(q)
  }, [q])

  useEffect(() => {
    const next = typed.trim()
    if (next === sent.current) return undefined
    const timer = setTimeout(() => {
      sent.current = next
      navigate(withFilters(window.location.search, { q: next }), { replace: true })
    }, 250)
    return () => clearTimeout(timer)
  }, [typed])

  const go = (changes) => navigate(withFilters(search, changes), { replace: true })
  const clear = () => navigate('/ledger', { replace: true })
  const known = items.data?.items ?? []
  const chosen = known.find((i) => i.id === item)
  const name = (entry) => {
    const thing = known.find((i) => i.id === entry.item)
    return thing ? `${thing.name}: ${thing.parts.find((p) => p.id === entry.part)?.name.toLowerCase()}` : entry.item
  }

  return (
    <div className="page ledger">
      <h1>Fix ledger</h1>
      <p className="lede">Everything that has reached a bench, including the ones that beat us. Search it before you make a trip.</p>

      <form className="filters" role="search" onSubmit={(event) => event.preventDefault()}>
        <div className="field">
          <label htmlFor="q">Search the notes</label>
          <input id="q" type="search" value={typed} maxLength={60} placeholder="moth, fuse, glue" onChange={(e) => setTyped(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="item">Thing</label>
          <select id="item" value={item} onChange={(e) => go({ item: e.target.value, part: '' })}>
            <option value="">All six</option>
            {known.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="part">Part</label>
          <select id="part" value={part} disabled={!chosen} onChange={(e) => go({ part: e.target.value })}>
            <option value="">{chosen ? 'Any part' : 'Choose a thing first'}</option>
            {chosen?.parts.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </div>
        <fieldset className="chips">
          <legend>How it went</legend>
          {[['', 'All'], ...Object.entries(OUTCOMES).map(([id, o]) => [id, o.label])].map(([id, label]) => (
            <label key={id}>
              <input type="radio" name="outcome" checked={outcome === id} onChange={() => go({ outcome: id })} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
      </form>

      {error && <Status error={error} onRetry={reload} />}
      {!data && !error && <Status />}
      {data && (
        <div aria-busy={loading}>
          <p className="ledger__count" role="status">
            {data.total === 0 ? 'Nothing matches' : `${plural(data.total, 'entry', 'entries')}${data.pages > 1 ? `, page ${data.page} of ${data.pages}` : ''}`}
          </p>
          {data.total === 0 && (
            <p>
              Try fewer letters, or <button type="button" className="link" onClick={clear}>start again with everything</button>. If nobody has
              brought one yet, <Link to="/mend">yours could be the first</Link>.
            </p>
          )}
          <ol className="entries">
            {data.entries.map((entry) => (
              <li key={entry.id}>
                <span className={`tag tag--${entry.outcome}`}>{OUTCOMES[entry.outcome].label}</span>
                <p className="entries__what">{name(entry)}</p>
                <p className="entries__note">{entry.note}.</p>
                <p className="entries__who">{entry.repairer}, <time dateTime={entry.date}>{shortDate(entry.date)}</time></p>
              </li>
            ))}
          </ol>
          {data.pages > 1 && (
            <nav className="pages" aria-label="Ledger pages">
              {data.page > 1 && <Link to={withFilters(search, { page: data.page - 1 > 1 ? data.page - 1 : '' })}>Newer</Link>}
              {data.page < data.pages && <Link to={withFilters(search, { page: data.page + 1 })}>Older</Link>}
            </nav>
          )}
        </div>
      )}
    </div>
  )
}
