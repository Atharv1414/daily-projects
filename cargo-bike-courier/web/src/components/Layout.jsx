import { Link } from '../lib/router.jsx'

function Wordmark() {
  return (
    <svg className="wordmark__mark" viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="24" cy="24" r="21" className="wordmark__ring" />
      <path d="M6 30 C14 22 20 26 26 18 S38 10 44 14" className="wordmark__hill" />
      <circle cx="16" cy="33" r="5" className="wordmark__wheel" />
      <circle cx="33" cy="33" r="5" className="wordmark__wheel" />
      <path d="M16 33 L23 24 L33 33 M23 24 L29 24" className="wordmark__frame" />
    </svg>
  )
}

const NAV = [
  ['/send', 'Send a parcel'],
  ['/track', 'Track'],
  ['/riders', 'Riders'],
  ['/co-op', 'The co-op'],
]

export default function Layout({ children }) {
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="masthead">
        <Link to="/" className="wordmark" aria-label="Steepside Cargo Co-op, home">
          <Wordmark />
          <span className="wordmark__text">
            Steepside <span>Cargo Co-op</span>
          </span>
        </Link>
        <nav aria-label="Main">
          <ul className="nav">
            {NAV.map(([to, label]) => (
              <li key={to}>
                <Link to={to} nav className="nav__link">
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main id="main" className="main">
        {children}
      </main>
      <footer className="footer">
        <div className="footer__grid">
          <p>
            <strong>Steepside Cargo Co-op</strong> is a rider-owned cargo-bike courier in Kelderby.
            Monday to Saturday, 08:00 to 18:00.
          </p>
          <p className="footer__disclaimer">
            Steepside and Kelderby are invented for a portfolio project: neither is real. Bookings go only to this
            demo&rsquo;s own server, nothing is sent to anyone else, and no payment is taken.
          </p>
        </div>
      </footer>
    </>
  )
}
