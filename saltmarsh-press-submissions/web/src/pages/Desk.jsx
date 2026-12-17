import { useState } from 'react'
import { request, useResource } from '../api.js'
import CalibrationChart from '../components/CalibrationChart.jsx'
import { shortDate, signed, thousands } from '../lib/format.js'
import { setSearchParam, useLocation } from '../router.jsx'
import { saveToken, savedToken } from '../session.js'
import SignIn from './SignIn.jsx'

const SORTS = { calibrated: 'Calibrated score', raw: 'Raw score', oldest: 'Waiting longest' }

function Row({ item, token, onDecided }) {
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState('')
  const moved = item.raw_rank - item.rank
  async function decide(decision) {
    try {
      await request(`/desk/${item.ref}/decision`, { method: 'POST', token, body: { decision } })
      onDecided(`${item.title}: ${decision === 'full_requested' ? 'full manuscript requested' : 'declined'}.`)
    } catch (e) {
      setMessage(e.message)
    }
  }
  return (
    <li className="shortlist__item">
      <div className="shortlist__main">
        <span className="shortlist__rank">{item.rank}</span>
        <div className="shortlist__what">
          <h3 className="shortlist__title">{item.title}</h3>
          <p className="shortlist__meta">
            {item.ref} · {item.genre} · {thousands(item.words)} words · in since {shortDate(item.received)}
          </p>
        </div>
        <div className="shortlist__scores">
          <span className="score score--cal" title="Calibrated">
            {item.calibrated.toFixed(1)}
          </span>
          <span className="score score--raw">raw {item.raw.toFixed(1)}</span>
          {moved !== 0 && (
            <span className={`move ${moved > 0 ? 'move--up' : 'move--down'}`}>
              {moved > 0 ? `▲ ${moved}` : `▼ ${-moved}`}
              <span className="visually-hidden"> places after calibration</span>
            </span>
          )}
        </div>
        <button type="button" className="button button--quiet button--small" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Hide reads' : 'Reads'}
          <span className="visually-hidden"> for {item.title}</span>
        </button>
      </div>
      {open && (
        <div className="shortlist__detail">
          <p>{item.pitch}</p>
          <table className="reads">
            <caption className="visually-hidden">Reads of {item.title}</caption>
            <thead>
              <tr>
                <th scope="col">Reader</th>
                <th scope="col">Voice</th>
                <th scope="col">Premise</th>
                <th scope="col">Prose</th>
                <th scope="col">Fit</th>
                <th scope="col">Total</th>
                <th scope="col">Adjusted</th>
              </tr>
            </thead>
            <tbody>
              {item.reads.map((r, i) => (
                <tr key={i}>
                  <th scope="row">{r.reader}</th>
                  <td>{r.scores.voice}</td>
                  <td>{r.scores.premise}</td>
                  <td>{r.scores.prose}</td>
                  <td>{r.scores.fit}</td>
                  <td>{r.total}</td>
                  <td>{r.adjusted}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {message && <p className="notice notice--error">{message}</p>}
          <div className="form__actions">
            <button type="button" className="button button--quiet" onClick={() => decide('declined')}>
              Decline
            </button>
            <button type="button" className="button button--primary" onClick={() => decide('full_requested')}>
              Request the full manuscript
            </button>
          </div>
        </div>
      )}
    </li>
  )
}

export default function Desk() {
  const [token, setToken] = useState(savedToken)
  const { search } = useLocation()
  const params = new URLSearchParams(search)
  const genre = params.get('genre') ?? ''
  const sort = SORTS[params.get('sort')] ? params.get('sort') : 'calibrated'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const query = new URLSearchParams({ sort, page: String(page), per_page: '8' })
  if (genre) query.set('genre', genre)
  const list = useResource(token ? `/desk?${query}` : null, token)
  const calibration = useResource(token ? '/desk/calibration' : null, token)
  const [notice, setNotice] = useState('')

  if (!token) {
    return (
      <SignIn
        title="The editor’s desk"
        lede="Manuscripts both readers have finished, ranked with each reader’s harshness or generosity taken out."
        demo="SALT-EDIT-0001"
        onSignedIn={(t) => setToken(t)}
      />
    )
  }
  if (list.error?.status === 403) {
    return (
      <section className="page page--narrow">
        <h1>Editors only</h1>
        <p className="notice">That token belongs to a reader. Sign in with an editor&rsquo;s token to see the desk.</p>
        <button type="button" className="button button--quiet" onClick={() => (saveToken(''), setToken(''))}>
          Use a different token
        </button>
      </section>
    )
  }
  const data = list.data
  const cal = calibration.data
  return (
    <section className="page page--wide">
      <header className="page__head page__head--row">
        <div>
          <p className="eyebrow">{data ? `${data.total} manuscripts with an editor` : 'Loading…'}</p>
          <h1>The editor&rsquo;s desk</h1>
        </div>
        <button type="button" className="button button--quiet" onClick={() => (saveToken(''), setToken(''))}>
          Sign out
        </button>
      </header>
      {notice && (
        <p className="notice notice--ok" role="status">
          {notice}
        </p>
      )}
      <div className="desk">
        <div className="desk__list">
          {data && (
            <div className="filters">
              <div className="chips__row" role="group" aria-label="Filter by kind of book">
                {['', ...data.genres].map((g) => (
                  <button
                    key={g || 'all'}
                    type="button"
                    className="chip chip--button"
                    aria-pressed={genre === g}
                    onClick={() => {
                      setSearchParam('page', null)
                      setSearchParam('genre', g || null)
                    }}
                  >
                    {g || 'All'}
                  </button>
                ))}
              </div>
              <label className="filters__sort">
                Sort by{' '}
                <select value={sort} onChange={(e) => setSearchParam('sort', e.target.value === 'calibrated' ? null : e.target.value)}>
                  {Object.entries(SORTS).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          )}
          {list.status === 'loading' && <p className="loading">Fetching the shortlist…</p>}
          {list.status === 'error' && <p className="notice notice--error">{list.error.message}</p>}
          {data && data.items.length === 0 && <p className="notice">Nothing of that kind is waiting.</p>}
          <h2 className="visually-hidden">Shortlist</h2>
          {data && (
            <ol className="shortlist">
              {data.items.map((item) => (
                <Row
                  key={item.ref}
                  item={item}
                  token={token}
                  onDecided={(m) => {
                    setNotice(m)
                    list.reload()
                  }}
                />
              ))}
            </ol>
          )}
          {data && data.pages > 1 && (
            <nav className="pager" aria-label="Shortlist pages">
              <button type="button" className="button button--quiet button--small" disabled={page <= 1} onClick={() => setSearchParam('page', page - 1 > 1 ? page - 1 : null)}>
                Previous
              </button>
              <span>
                Page {page} of {data.pages}
              </span>
              <button type="button" className="button button--quiet button--small" disabled={page >= data.pages} onClick={() => setSearchParam('page', page + 1)}>
                Next
              </button>
            </nav>
          )}
        </div>
        {cal && (
          <aside className="desk__calibration" aria-labelledby="cal-title">
            <h2 id="cal-title">Reader calibration</h2>
            <p>
              Scores out of 20, relative to the other readers on the same manuscripts. A harsh reader&rsquo;s 12 is worth a
              generous reader&rsquo;s 16, so the desk adds or takes away the difference.
            </p>
            <CalibrationChart readers={cal.readers} />
            <dl className="facts">
              <div>
                <dt>Agreement between first two reads</dt>
                <dd>
                  {cal.agreement.raw_kappa.toFixed(2)} raw → <strong>{cal.agreement.calibrated_kappa.toFixed(2)}</strong> calibrated
                </dd>
              </div>
              <div>
                <dt>Last window&rsquo;s {cal.history.requested} full-manuscript requests</dt>
                <dd>
                  raw scores ranked {cal.history.raw_hits} in the top {cal.history.requested}; calibrated, <strong>{cal.history.calibrated_hits}</strong>
                </dd>
              </div>
            </dl>
            <table className="reads reads--compact">
              <caption className="visually-hidden">Reader calibration figures</caption>
              <thead>
                <tr>
                  <th scope="col">Reader</th>
                  <th scope="col">Reads</th>
                  <th scope="col">Lean</th>
                </tr>
              </thead>
              <tbody>
                {cal.readers.map((r) => (
                  <tr key={r.id}>
                    <th scope="row">{r.name}</th>
                    <td>{r.reads}</td>
                    <td>{signed(r.leniency)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </aside>
        )}
      </div>
    </section>
  )
}
