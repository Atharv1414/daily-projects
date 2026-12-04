const SHEETS = [
  { href: '#/', label: 'Overview', no: '01', match: (p) => p === '/' },
  { href: '#/plots', label: 'Plots', no: '02', match: (p) => p.startsWith('/plots') },
  { href: '#/guide', label: 'Self-build guide', no: '03', match: (p) => p === '/guide' },
  { href: '#/enquire', label: 'Enquire', no: '04', match: (p) => p === '/enquire' },
]

export function Header({ path }) {
  return (
    <header className="masthead">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to content</a>
      <a className="masthead__brand" href="#/">
        <svg viewBox="0 0 40 40" aria-hidden="true" className="masthead__mark">
          <rect x="3" y="3" width="34" height="34" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M3 22h34M14 3v34M27 22v15" stroke="currentColor" strokeWidth="1.5" />
          <circle cx="30" cy="10" r="4" className="masthead__sun" />
        </svg>
        <span>
          <span className="masthead__name">Harrowfield Lane</span>
          <span className="masthead__sub">Community self-build · Ashby Cottrell</span>
        </span>
      </a>
      <nav aria-label="Main">
        <ul className="sheets">
          {SHEETS.map((s) => (
            <li key={s.href}>
              <a href={s.href} aria-current={s.match(path) ? 'page' : undefined}>
                <span className="sheets__no" aria-hidden="true">{s.no}</span> {s.label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="footer__block">
        <p className="mono">Harrowfield Lane Self-Build CLT · Sheet set rev. C · Dec 2026</p>
        <p>
          Harrowfield Lane, Ashby Cottrell and its community land trust are made up for a portfolio project. Plots,
          prices and people are fictional. Nothing you type on this site is sent anywhere; your shortlist stays in this
          browser.
        </p>
      </div>
      <dl className="footer__facts mono">
        <div><dt>Plots</dt><dd>14 serviced</dd></div>
        <div><dt>Grid ref.</dt><dd>52.62° N, 1.05° W (fictional)</dd></div>
        <div><dt>Planning</dt><dd>Outline consent with design code</dd></div>
      </dl>
    </footer>
  )
}
