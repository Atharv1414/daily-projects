import { Link } from '../lib/router.jsx'

function Wordmark() {
  return (
    <svg className="wordmark__mark" viewBox="0 0 48 48" aria-hidden="true">
      <circle cx="24" cy="24" r="21" className="wordmark__ring" />
      <path d="M8 34 C18 34 18 14 28 14 S38 24 42 24" className="wordmark__strand" />
      <circle cx="8" cy="34" r="3.5" className="wordmark__node" />
      <circle cx="42" cy="24" r="3.5" className="wordmark__node" />
    </svg>
  )
}

const NAV = [
  ['/check', 'Check your address'],
  ['/build', 'Build plan'],
  ['/how-it-works', 'How it works'],
]

export default function Layout({ children }) {
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="masthead">
        <div className="masthead__inner">
          <Link to="/" className="wordmark" aria-label="Brindlecombe Fibre, home">
            <Wordmark />
            <span className="wordmark__text">
              Brindlecombe <strong>Fibre</strong>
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
        </div>
      </header>
      <main id="main" className="page">
        {children}
      </main>
      <footer className="footer">
        <div className="footer__inner">
          <p>
            <strong>Brindlecombe Fibre</strong> is a community benefit society laying full fibre, one street cabinet at a
            time. Every area is built only when its neighbours have pledged enough to pay for it.
          </p>
          <p className="footer__note">
            A portfolio project: Brindlecombe, its streets and the co-op are invented. Pledges go only to the demo API
            running alongside this site, and no real broadband is ordered.
          </p>
        </div>
      </footer>
    </>
  )
}
