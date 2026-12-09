import { openStatus } from '../lib/booking.js'

export const NAV = [
  { path: '/', label: 'Home' },
  { path: '/wall', label: 'The wall' },
  { path: '/logbook', label: 'Logbook' },
  { path: '/book', label: 'Book' },
  { path: '/visit', label: 'Prices & visit' },
]

function Mark() {
  // A candle flame inside a hold: the mill made candles before it held climbers.
  return (
    <svg className="mark" viewBox="0 0 40 40" aria-hidden="true">
      <path d="M6 26c0-9 7-18 15-18s13 6 13 14-6 12-14 12S6 33 6 26z" className="mark__hold" />
      <path d="M20 13c3 4 5 7 5 10a5 5 0 0 1-10 0c0-3 2-6 5-10z" className="mark__flame" />
    </svg>
  )
}

export function Header({ path }) {
  const status = openStatus()
  return (
    <header className="masthead">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className="masthead__inner">
        <a className="brand" href="#/">
          <Mark />
          <span className="brand__name">
            Tallowmill <small>Climbing Centre</small>
            <span className="visually-hidden">, home</span>
          </span>
        </a>
        <nav className="nav" aria-label="Main">
          <ul>
            {NAV.map((item) => {
              const current = item.path === '/' ? path === '/' : path.startsWith(item.path)
              return (
                <li key={item.path}>
                  <a href={`#${item.path}`} aria-current={current ? 'page' : undefined} className={current ? 'is-current' : undefined}>
                    {item.label}
                  </a>
                </li>
              )
            })}
          </ul>
        </nav>
        <p className={`status ${status.open ? 'is-open' : ''}`}>
          <span className="status__dot" aria-hidden="true" />
          {status.text}
        </p>
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer__inner">
        <div>
          <p className="footer__name">Tallowmill Climbing Centre</p>
          <p>Unit 3, Chandlers Yard, Ashby Fold. Bouldering only, no ropes, all levels.</p>
        </div>
        <p className="footer__note">
          Tallowmill is not a real climbing centre and Ashby Fold is not a real town. This is a portfolio site: nothing you type is sent anywhere, and your logbook stays in this browser.
        </p>
      </div>
    </footer>
  )
}
