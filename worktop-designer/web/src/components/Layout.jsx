import { Link, useLocation } from '../router.jsx'

const NAV = [
  ['/design', 'Design a worktop'],
  ['/timbers', 'Timbers'],
  ['/workshop', 'Lead times'],
]

export function Mark() {
  return (
    <svg className="mark" viewBox="0 0 48 48" aria-hidden="true">
      <rect x="4" y="10" width="40" height="28" rx="3" className="mark__board" />
      <path d="M4 20h40M4 28h40" className="mark__grain" />
      <path d="M26 6v36" className="mark__kerf" />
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
        <Link to="/" className="brand" aria-label="Ashgrove Joinery, home">
          <Mark />
          <span>
            Ashgrove <em>Joinery</em>
          </span>
        </Link>
        <nav aria-label="Main">
          <ul>
            {NAV.map(([to, label]) => (
              <li key={to}>
                <Link to={to} aria-current={path.startsWith(to) ? 'page' : undefined}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main id="main" tabIndex={-1}>
        {children}
      </main>
      <footer className="titleblock">
        <dl>
          <div>
            <dt>Workshop</dt>
            <dd>Ashgrove Joinery, Unit 4, Ashgrove Mill, Sheffield</dd>
          </div>
          <div>
            <dt>Made to order</dt>
            <dd>Solid oak, walnut, iroko and beech worktops, cut to your drawing</dd>
          </div>
          <div>
            <dt>Scale</dt>
            <dd>Not to scale (your screen is)</dd>
          </div>
          <div className="titleblock__note">
            <dt>Please note</dt>
            <dd>
              Ashgrove Joinery is invented for a portfolio project. No order is placed, no payment is taken and nothing you type
              leaves this demo’s own server.
            </dd>
          </div>
        </dl>
      </footer>
    </>
  )
}
