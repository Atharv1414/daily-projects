import { Link, useLocation } from '../router.jsx'

const NAV = [
  { to: '/', label: 'The press' },
  { to: '/submit', label: 'Submit' },
  { to: '/status', label: 'Check a submission' },
  { to: '/read', label: 'Readers' },
  { to: '/desk', label: 'Editors' },
]

export function Wordmark() {
  return (
    <svg className="wordmark__mark" viewBox="0 0 40 40" aria-hidden="true" focusable="false">
      <path d="M4 26 Q 12 20 20 26 T 36 26" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M4 32 Q 12 26 20 32 T 36 32" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" opacity="0.55" />
      <path d="M20 22 V6 M20 10 L14 6 M20 14 L26 9 M20 18 L15 14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  )
}

export default function Layout({ children }) {
  const { path } = useLocation()
  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="masthead">
        <Link to="/" className="wordmark" aria-label="Saltmarsh Press, home">
          <Wordmark />
          <span className="wordmark__name">
            Saltmarsh <em>Press</em>
          </span>
        </Link>
        <nav aria-label="Main">
          <ul className="nav">
            {NAV.map((item) => {
              const current = item.to === '/' ? path === '/' : path.startsWith(item.to)
              return (
                <li key={item.to}>
                  <Link to={item.to} className="nav__link" aria-current={current ? 'page' : undefined}>
                    {item.label}
                  </Link>
                </li>
              )
            })}
          </ul>
        </nav>
      </header>
      <main id="main" tabIndex={-1}>
        {children}
      </main>
      <footer className="footer">
        <div className="footer__inner">
          <p>
            <strong>Saltmarsh Press is not a real publisher.</strong> This is a portfolio project. Nothing you type
            leaves this demo&rsquo;s own server, no email is ever sent, and the books, readers and authors are invented.
          </p>
          <p className="footer__small">The Old Net Loft, Hythe Quay, Maldon (also invented). Open to submissions twice a year.</p>
        </div>
      </footer>
    </>
  )
}
