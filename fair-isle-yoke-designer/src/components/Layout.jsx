import { countItems, useBasket } from '../lib/basket.js'
import KnitBand from './KnitBand.jsx'

const NAV = [['/design', 'Design'], ['/yarn', 'Yarn'], ['/tension', 'Tension'], ['/visit', 'Visit']]

export default function Layout({ path, children }) {
  const count = countItems(useBasket())
  const current = (to) => (path === to ? 'page' : undefined)
  const skip = (event) => {
    // Addresses use the hash, so a plain #main link would change the page.
    event.preventDefault()
    document.getElementById('main').focus()
  }
  return (
    <>
      <a className="skip" href="#main" onClick={skip}>Skip to content</a>
      <header className="masthead">
        <a className="masthead__name" href="#/" aria-current={current('/')}>Skerravoe <span>Wool Shed</span></a>
        <nav aria-label="Main">
          <ul className="masthead__nav">
            {NAV.map(([to, label]) => <li key={to}><a href={`#${to}`} aria-current={current(to)}>{label}</a></li>)}
            <li>
              <a href="#/basket" aria-current={current('/basket')}>
                Basket <span className="masthead__count"><span className="sr-only">, items: </span>{count}</span>
              </a>
            </li>
          </ul>
        </nav>
      </header>
      <main id="main" tabIndex={-1}>{children}</main>
      <footer className="footer">
        <KnitBand motif="wave" ground="bilberry" colour="lichen" />
        <div className="footer__inner">
          <p className="footer__name">Skerravoe Wool Shed</p>
          <p>The Old Net Store, North Pier, Skerravoe. Open Tuesday to Saturday, 10 to 4.</p>
          <p className="footer__small">
            Skerravoe is made up and so is the shop. This is a portfolio project: no orders are taken, nothing you type is sent
            anywhere, and the basket stays in this browser.
          </p>
        </div>
      </footer>
    </>
  )
}
