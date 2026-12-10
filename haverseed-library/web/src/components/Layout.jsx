import { useEffect, useRef } from 'react'
import { useBasket } from '../lib/basket.js'
import { Link, useLocation } from '../router.jsx'

const NAV = [
  ['/seeds', 'Seeds'],
  ['/saving', 'Saving seed'],
  ['/card', 'My card'],
]

export function Header() {
  const { path } = useLocation()
  const basket = useBasket()
  const current = (to) => (path.startsWith(to) ? 'page' : undefined)
  return (
    <header className="top">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <Link to="/" className="brand" aria-label="Haverseed Seed Library, home">
        Haverseed
      </Link>
      <nav aria-label="Main" className="top__nav">
        {NAV.map(([to, label]) => (
          <Link key={to} to={to} aria-current={current(to)}>
            {label}
          </Link>
        ))}
      </nav>
      <Link to="/borrow" className="top__basket" aria-current={current('/borrow')}>
        Basket <span className="top__count">{basket.length}</span>
      </Link>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="foot">
      <p className="foot__name">Haverseed Seed Library</p>
      <p>The old signal box, Canal Side, Haverseed. Open Saturdays, 10:00 to 13:00.</p>
      <p>
        A portfolio project. Haverseed is not a real place and the library, its members and its varieties are invented.
        Nothing you type leaves this site&apos;s own demo system. The sowing months and seed-saving advice are ordinary
        UK practice.
      </p>
    </footer>
  )
}

/** Sets the title and moves focus to the heading after navigation, as a full page load would. */
export function usePageHeading(title) {
  const heading = useRef(null)
  const { path } = useLocation()
  useEffect(() => {
    document.title = title === 'Haverseed Seed Library' ? title : `${title} | Haverseed Seed Library`
  }, [title])
  useEffect(() => {
    if (window.history.state !== null) heading.current?.focus({ preventScroll: true })
    window.scrollTo?.(0, 0)
  }, [path])
  return heading
}

export function Page({ title, lede, children, className = '' }) {
  const heading = usePageHeading(title)
  return (
    <main id="main" className={`page ${className}`}>
      <div className="page__head">
        <h1 ref={heading} tabIndex={-1}>
          {title}
        </h1>
        {lede && <p className="lede">{lede}</p>}
      </div>
      {children}
    </main>
  )
}

export const Loading = ({ label }) => (
  <p className="loading" role="status">
    {label}
  </p>
)

export function Problem({ error, onRetry }) {
  return (
    <div className="problem" role="alert">
      <p>{error.message}</p>
      {onRetry && (
        <button type="button" className="button button--line" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}
