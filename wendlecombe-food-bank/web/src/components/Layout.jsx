import { useEffect, useRef } from 'react'
import { Link, useLocation } from '../router.jsx'

const NAV = [
  ['/', 'Home'],
  ['/give', 'Give food'],
  ['/help', 'Get help'],
  ['/impact', 'Our year'],
  ['/volunteer', 'Volunteers'],
]

function Mark() {
  // A shelf-edge ticket with a tin on it: the food bank's mark.
  return (
    <svg className="mark" viewBox="0 0 40 40" aria-hidden="true" focusable="false">
      <rect x="3" y="28" width="34" height="9" rx="1.5" className="mark__ticket" />
      <rect x="12" y="6" width="16" height="20" rx="3" className="mark__tin" />
      <rect x="12" y="11" width="16" height="9" className="mark__label" />
      <line x1="6" y1="32.5" x2="20" y2="32.5" className="mark__line" />
    </svg>
  )
}

export function Header() {
  const { path } = useLocation()
  const active = (to) => (to === '/' ? path === '/' : path.startsWith(to))
  return (
    <header className="masthead">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className="masthead__inner">
        <Link to="/" className="brand">
          <Mark />
          <span className="brand__name">
            Wendlecombe <span>Food Bank</span>
          </span>
        </Link>
        <nav aria-label="Main">
          <ul className="nav">
            {NAV.map(([to, label]) => (
              <li key={to}>
                <Link to={to} className="nav__link" aria-current={active(to) ? 'page' : undefined}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer__inner">
        <p className="footer__title">Wendlecombe Food Bank</p>
        <p>
          Unit 4, Mill Lane Yard, Wendlecombe. Open Monday, Wednesday and Friday 10:00 to 13:00, Saturday 10:00 to
          12:00.
        </p>
        <p className="footer__note">
          A portfolio project. Wendlecombe and its food bank are not real, every voucher and donation here is invented,
          and nothing you type is sent anywhere except this site&apos;s own demo API.
        </p>
      </div>
    </footer>
  )
}

/** Moves focus to the page heading after client-side navigation, as a full load would. */
export function Page({ title, docTitle, kicker, lede, children, className = '' }) {
  const heading = useRef(null)
  const { path } = useLocation()
  useEffect(() => {
    document.title = `${docTitle ?? title} | Wendlecombe Food Bank`
  }, [title, docTitle])
  useEffect(() => {
    if (window.history.state !== null) heading.current?.focus({ preventScroll: true })
    window.scrollTo?.(0, 0)
  }, [path])
  return (
    <main id="main" className={`page ${className}`}>
      <header className="page__head">
        {kicker && <p className="kicker">{kicker}</p>}
        <h1 ref={heading} tabIndex={-1}>
          {title}
        </h1>
        {lede && <p className="lede">{lede}</p>}
      </header>
      {children}
    </main>
  )
}

export function Loading({ label = 'Loading' }) {
  return (
    <p className="status status--loading" role="status">
      {label}…
    </p>
  )
}

export function ErrorNote({ error, onRetry }) {
  return (
    <div className="status status--error" role="alert">
      <p>{error?.message ?? 'Something went wrong.'}</p>
      {onRetry && (
        <button type="button" className="button button--quiet" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}
