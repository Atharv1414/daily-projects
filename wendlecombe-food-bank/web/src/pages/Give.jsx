import { useMemo, useState } from 'react'
import { paths, useResource } from '../api.js'
import { ErrorNote, Loading, Page } from '../components/Layout.jsx'
import { STATUS_TEXT, coverText } from '../lib/format.js'
import { encodeList, parseList, suggestions, toggle } from '../lib/shopping.js'
import { setSearchParam, useSearchParam } from '../router.jsx'

const DROP_OFFS = [
  ['Tesmart, Wendle Road', 'Trolley by the exit, any time the store is open'],
  ['Co-op, Market Square', 'Crate by the tills, 7:00 to 22:00'],
  ["St Aldhelm's Church porch", 'Sundays 9:00 to 13:00'],
  ['The food bank, Mill Lane Yard', 'Opening hours, or ring the bell'],
]

const PLEASE_NOT = [
  'Anything past its use-by date, or fresh and chilled food',
  'Opened packets, home-made food or alcohol',
  'Glass jars of baby food (we cannot check the seals)',
]

function ShoppingList({ chosen, items, onRemove }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }
  const byName = items.filter((i) => chosen.includes(i.sku))
  return (
    <section className="list panel panel--ticket" aria-labelledby="list-heading">
      <h2 id="list-heading">Your shopping list</h2>
      {byName.length === 0 ? (
        <p className="list__empty">Tick items on the left to build a list you can print or send to friends.</p>
      ) : (
        <ul className="list__items">
          {byName.map((i) => (
            <li key={i.sku}>
              <span>{i.name}</span>
              <button type="button" className="link-button" onClick={() => onRemove(i.sku)}>
                Remove<span className="visually-hidden"> {i.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="list__actions">
        <button type="button" className="button" onClick={copy} disabled={byName.length === 0}>
          Copy link to this list
        </button>
        <button type="button" className="button button--quiet" onClick={() => window.print()} disabled={byName.length === 0}>
          Print
        </button>
      </div>
      <p className="list__status" role="status">
        {copied ? 'Link copied. Anyone who opens it sees the same list.' : ''}
      </p>
    </section>
  )
}

export default function Give() {
  const shelf = useResource(paths.shelf())
  const catalogue = useResource(paths.catalogue())
  const listParam = useSearchParam('list')
  const showAll = useSearchParam('show') === 'all'
  const items = useMemo(() => catalogue.data?.items ?? [], [catalogue.data])
  const known = useMemo(() => new Set(items.map((i) => i.sku)), [items])
  const chosen = parseList(listParam, known)
  const setChosen = (next) => setSearchParam('list', encodeList(next))

  const needs = shelf.data?.needs ?? []
  const shown = showAll ? items : suggestions(needs, items)
  const statusFor = new Map((shelf.data?.categories ?? []).map((c) => [c.category, c]))

  return (
    <Page
      title="Give food"
      kicker="Donate"
      lede="Every tin is counted, dated and given out in date order. These are the things we are running out of right now; your list is saved in the link, so you can share it."
    >
      {(shelf.status === 'loading' || catalogue.status === 'loading') && <Loading />}
      {shelf.status === 'error' && <ErrorNote error={shelf.error} onRetry={shelf.reload} />}
      {catalogue.status === 'error' && <ErrorNote error={catalogue.error} onRetry={catalogue.reload} />}
      {shelf.data && catalogue.data && (
        <div className="give">
          <fieldset className="pick">
            <legend>{showAll ? 'Everything we stock' : 'Most needed right now'}</legend>
            <div className="pick__toggle">
              <button type="button" className="link-button" onClick={() => setSearchParam('show', showAll ? null : 'all')}>
                {showAll ? 'Only show what we need' : 'Show everything we stock'}
              </button>
            </div>
            {shown.length === 0 && <p>Nothing is short this week, so anything on the full list helps.</p>}
            <ul className="pick__list">
              {shown.map((item) => {
                const category = statusFor.get(item.category)
                const id = `pick-${item.sku}`
                return (
                  <li key={item.sku} className="pick__item">
                    <input
                      id={id}
                      type="checkbox"
                      checked={chosen.includes(item.sku)}
                      onChange={() => setChosen(toggle(chosen, item.sku))}
                    />
                    <label htmlFor={id}>
                      <span className="pick__name">{item.name}</span>
                      {category && (
                        <span className={`pill pill--${category.status}`}>
                          {STATUS_TEXT[category.status]} · {coverText(category.days_of_cover)}
                        </span>
                      )}
                    </label>
                  </li>
                )
              })}
            </ul>
          </fieldset>
          <ShoppingList chosen={chosen} items={items} onRemove={(sku) => setChosen(toggle(chosen, sku))} />
        </div>
      )}
      <div className="columns">
        <section aria-labelledby="where-heading">
          <h2 id="where-heading">Where to drop it off</h2>
          <ul className="plain-list">
            {DROP_OFFS.map(([place, when]) => (
              <li key={place}>
                <strong>{place}</strong>
                <span>{when}</span>
              </li>
            ))}
          </ul>
        </section>
        <section aria-labelledby="not-heading">
          <h2 id="not-heading">Please do not give</h2>
          <ul className="plain-list plain-list--bullets">
            {PLEASE_NOT.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          <p className="footnote">
            Tins and dried food can still be given out a little after their best-before date (never their use-by date),
            so please do not throw those away: bring them in and we will check them.
          </p>
        </section>
      </div>
    </Page>
  )
}
