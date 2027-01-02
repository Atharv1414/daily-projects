import { Link } from '../lib/router.jsx'

const NAV = [
  ['/sailings', 'Sailings'],
  ['/deck', 'The deck'],
  ['/islands', 'The islands'],
  ['/booking', 'Your booking'],
]

function Mark() {
  return (
    <svg className="mark" viewBox="0 0 64 30" aria-hidden="true">
      <path className="mark__hull" d="M2 17h60l-5 11H11z" />
      <path className="mark__house" d="M14 17V9h16v8zM34 17v-5h20v5z" />
      <path className="mark__funnel" d="M20 9V2h6v7z" />
    </svg>
  )
}

export function Layout({ children }) {
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <header className="header">
        <div className="header__inner wrap">
          <Link to="/" className="brand"><Mark /><span>Hestray Ferries</span></Link>
          <nav aria-label="Main">
            <ul className="nav">
              {NAV.map(([to, label]) => (
                <li key={to}><Link to={to} nav>{label}</Link></li>
              ))}
            </ul>
          </nav>
        </div>
      </header>
      <main id="main">{children}</main>
      <footer className="footer">
        <div className="wrap footer__inner">
          <p>MV Tystie. 32.5 metres of deck, 95 people, one ramp.</p>
          <p>
            Hestray Ferries is not a real company and there is no such island. This is a portfolio project:
            nothing is charged and no email is sent.
          </p>
        </div>
      </footer>
    </>
  )
}
