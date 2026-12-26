import { Link } from '../router.jsx'

const LINKS = [['/listen', 'Read your chart'], ['/services', 'Visits and prices'], ['/clinic', 'The clinic'], ['/visits', 'Your visit']]

export default function Layout({ path, mainRef, children }) {
  return (
    <>
      <a className="skip" href="#main">Skip to the page</a>
      <header className="masthead">
        <Link to="/" className="masthead__name" aria-current={path === '/' ? 'page' : undefined}>
          <svg viewBox="0 0 44 24" aria-hidden="true">
            <circle cx="11" cy="12" r="7" className="ear-right" />
            <path d="M27 5l13 14M40 5L27 19" className="ear-left" />
          </svg>
          Wrenfield Hearing
        </Link>
        <nav aria-label="Main">
          {LINKS.map(([to, label]) => (
            <Link key={to} to={to} aria-current={path.startsWith(to) ? 'page' : undefined}>{label}</Link>
          ))}
          <Link to="/book" className="button button--small" aria-current={path === '/book' ? 'page' : undefined}>Book a visit</Link>
        </nav>
      </header>
      <main id="main" ref={mainRef} tabIndex={-1}>{children}</main>
      <footer className="footer">
        <p>14 Tenter Lane, Wrenfield. Open Monday to Friday and Saturday mornings.</p>
        <p>
          Wrenfield Hearing is not a real clinic, and nothing here is medical advice. In the online demo, bookings stay in your
          browser and nothing is sent. If your hearing drops suddenly, call NHS 111 today.
        </p>
      </footer>
    </>
  )
}
