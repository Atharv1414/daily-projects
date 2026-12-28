import { Link } from '../lib/router.jsx'

const PAGES = [
  ['/dances', 'Dances'],
  ['/evening', 'Plan a night'],
  ['/band', 'The band'],
  ['/book', 'Book'],
]

function Mark() {
  return (
    <svg className="mark" viewBox="0 0 44 30" aria-hidden="true">
      <rect x="0" y="0" width="44" height="7" />
      <rect className="mark__loose" x="0" y="11" width="44" height="7" />
      <rect x="0" y="23" width="44" height="7" />
    </svg>
  )
}

export default function Shell({ path, mainRef, children }) {
  return (
    <>
      <a className="skip" href="#main">
        Skip to the page
      </a>
      <header className="top">
        <Link to="/" className="top__name" aria-label="Loose Boards, home">
          <Mark />
          <span>Loose Boards</span>
        </Link>
        <nav aria-label="Main">
          <ul className="top__links">
            {PAGES.map(([to, label]) => (
              <li key={to}>
                <Link to={to} aria-current={path === to || path.startsWith(`${to}/`) ? 'page' : undefined}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main id="main" ref={mainRef} tabIndex={-1}>
        {children}
      </main>
      <footer className="foot">
        <p className="foot__name">Loose Boards Ceilidh Band</p>
        <p>
          Tarnbeck, the band, its dances and its diary are made up. This is a portfolio piece: nothing you type is sent
          anywhere, and no date is really booked.
        </p>
      </footer>
    </>
  )
}
