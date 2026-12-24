import { Link, useLocation } from '../router.jsx'

const NAV = [
  ['/mend', "What's broken?"],
  ['/ledger', 'Fix ledger'],
  ['/ticket', 'My ticket'],
]

export default function Layout({ children }) {
  const { path } = useLocation()
  return (
    <>
      <a className="skip" href="#main">Skip to the page</a>
      <header className="top">
        <Link to="/" className="brand" aria-label="Patchwell Repair Café, home">
          <svg viewBox="0 0 44 44" aria-hidden="true">
            <circle className="brand__disc" cx="22" cy="22" r="21" />
            <circle className="brand__rim" cx="22" cy="22" r="15" />
            <path className="brand__thread" d="M17 17l10 10M27 17L17 27" />
            {[[17, 17], [27, 17], [17, 27], [27, 27]].map(([x, y]) => (
              <circle key={`${x}${y}`} className="brand__hole" cx={x} cy={y} r="2.6" />
            ))}
          </svg>
          <span>Patchwell <br />Repair Café</span>
        </Link>
        <nav aria-label="Main">
          <ul>
            {NAV.map(([to, label]) => (
              <li key={to}>
                <Link to={to} aria-current={path === to ? 'page' : undefined}>{label}</Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>
      <main id="main" tabIndex="-1">{children}</main>
      <footer className="foot">
        <div>
          <p className="foot__name">Patchwell Repair Café</p>
          <p>The Old Drill Hall, Tenter Lane, Patchwell. Step-free, with a loo and a kettle that works.</p>
        </div>
        <div>
          <p>Free. There&rsquo;s a tin by the door for the hall and the spare fuses.</p>
          <p><Link to="/bench">For volunteers: today&rsquo;s bench</Link></p>
        </div>
        <p className="foot__small">
          Patchwell and its people are invented, and this is a portfolio project. Bookings go no further than the demo&rsquo;s
          own database, and the weights and carbon figures are rough estimates.
        </p>
      </footer>
    </>
  )
}
