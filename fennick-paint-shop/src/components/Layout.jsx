import { useBasket } from './Basket.jsx'

const NAV = [
  ['/colours', 'Colours'],
  ['/light', 'Light check'],
  ['/calculator', 'How much paint?'],
]

export function Header({ path }) {
  const { lines } = useBasket()
  const count = lines.reduce((n, l) => n + l.qty, 0)
  const current = (href) => path === href || (href === '/colours' && path.startsWith('/colour/'))
  return (
    <header className="site-header">
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>
        Skip to content
      </a>
      <div className="site-header__inner page">
        <a className="wordmark" href="#/" aria-label="Fennick Paint Works, home">
          <svg viewBox="0 0 40 40" aria-hidden="true" className="wordmark__mark">
            <rect x="4" y="6" width="9" height="28" fill="#3f6177" />
            <rect x="15.5" y="6" width="9" height="28" fill="#e2c15a" />
            <rect x="27" y="6" width="9" height="28" fill="#9c3f33" />
          </svg>
          <span>Fennick <em>Paint Works</em></span>
        </a>
        <nav aria-label="Main" className="site-nav">
          {NAV.map(([href, label]) => (
            <a key={href} href={`#${href}`} aria-current={current(href) ? 'page' : undefined}>{label}</a>
          ))}
          <a href="#/basket" className="site-nav__basket" aria-current={path === '/basket' ? 'page' : undefined}>
            Basket <span className="badge" aria-label={`${count} item${count === 1 ? '' : 's'}`}>{count}</span>
          </a>
        </nav>
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="page site-footer__inner">
        <p>
          <strong>Fennick Paint Works</strong> is not a real company and Porthfennick is not a real town. This is a portfolio
          website: there is no shop, no paint is sold and nothing you type is sent anywhere. Your basket stays in this browser.
        </p>
        <p className="site-footer__small">Prices shown include VAT at 20%. Colours on screen are a guide; order a tester pot before you paint.</p>
      </div>
    </footer>
  )
}
