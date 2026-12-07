import { branchStatus } from '../lib/branch.js'

const NAV = [
  { href: '#/borrow', label: 'Borrow', match: (p) => p === '/borrow' },
  { href: '#/save', label: 'Save', match: (p) => p === '/save' },
  { href: '#/join', label: 'Join', match: (p) => p === '/join' },
  { href: '#/help', label: 'Help & rates', match: (p) => p === '/help' },
]

export function Mark({ className }) {
  // A gorse sprig over a coin: gorse flowers on Brackenmoor all year round.
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true" className={className}>
      <circle cx="24" cy="24" r="21" className="mark__coin" />
      <circle cx="24" cy="24" r="16.5" className="mark__rim" />
      <path d="M24 38V16M24 27l-7-6M24 23l7-6M24 31l6-4" className="mark__stem" />
      <circle cx="24" cy="14" r="3" className="mark__flower" />
      <circle cx="16" cy="19.5" r="2.6" className="mark__flower" />
      <circle cx="32" cy="15.5" r="2.6" className="mark__flower" />
      <circle cx="31" cy="25.5" r="2.2" className="mark__flower" />
    </svg>
  )
}

export function Header({ path }) {
  const status = branchStatus()
  return (
    <header className="masthead">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>Skip to content</a>
      <div className="masthead__inner">
        <a className="brand" href="#/">
          <Mark className="brand__mark" />
          <span className="brand__words">
            <span className="brand__name">Brackenmoor</span>
            <span className="brand__sub">Credit Union</span>
          </span>
        </a>
        <nav aria-label="Main" className="nav">
          <ul>
            {NAV.map((n) => (
              <li key={n.href}>
                <a href={n.href} aria-current={n.match(path) ? 'page' : undefined}>{n.label}</a>
              </li>
            ))}
          </ul>
        </nav>
        <p className={`masthead__status ${status.open ? 'is-open' : ''}`}>
          <span className="dot" aria-hidden="true" /> Market Street branch: {status.text}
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
          <p className="footer__name">Brackenmoor & Ellerdale Credit Union</p>
          <p>14 Market Street, Brackenmoor BK1 4QA · 01632 960 418</p>
          <p>Owned by its members. Every member has one vote, whatever they save.</p>
        </div>
        <div className="footer__notice">
          <p><strong>This is a portfolio project.</strong> Brackenmoor Credit Union is not a real organisation, and BK and EL are made-up postcode areas.</p>
          <p>Nothing you type on this site is sent or stored anywhere. Loan figures for other lenders are illustrative calculations, not quotes.</p>
        </div>
      </div>
    </footer>
  )
}
