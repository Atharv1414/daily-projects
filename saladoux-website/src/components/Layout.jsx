import { ProduceSheet } from '../art/produce.jsx'
import { useOrder } from '../basket.js'
import { CAFE } from '../lib/cafe.js'
import { businessLines } from '../lib/details.js'
import { HOURS_LINE } from '../lib/hours.js'
import { Link } from '../router.jsx'
import { useShop } from '../shop.jsx'
import { OpenStatus } from './Hours.jsx'

const NAV = [['/menu', 'Menu'], ['/order', 'Build a bowl'], ['/visit', 'Find us']]

export const tel = (phone) => `tel:${phone.replace(/[\s()-]/g, '').replace(/^0/, '+44')}`

export default function Layout({ page, children }) {
  const { live, paused, cafe } = useShop()
  const count = useOrder().basket.items.reduce((n, i) => n + i.qty, 0)
  return (
    <div className="site" data-page={page}>
      <ProduceSheet />
      <a className="skip" href="#main">Skip to content</a>
      {live ? null : (
        <aside className="notice" aria-label="About this website">
          <p>A demo made to show Saladoux. The café doesn’t run it, and no real orders or payments are taken. <Link to="/for-saladoux">What it needs to go live</Link></p>
        </aside>
      )}
      <header className="header">
        <div className="header__inner">
          <Link className="wordmark" to="/" aria-label="Saladoux, home">Saladoux</Link>
          <nav aria-label="Main">
            <ul className="nav">{NAV.map(([to, label]) => <li key={to}><Link to={to}>{label}</Link></li>)}</ul>
          </nav>
          <Link className="basket-link" to="/checkout">
            Your order <span className="basket-link__count" aria-label={`${count} ${count === 1 ? 'item' : 'items'}`}>{count}</span>
          </Link>
        </div>
      </header>
      <noscript><p className="paused">Ordering online needs JavaScript, which is switched off in this browser. You can still see the menu, or call us on {cafe.phone}.</p></noscript>
      {paused ? <p className="paused" role="status">Online orders are paused at the moment. You can still order at the counter.</p> : null}
      <main id="main" tabIndex={-1}>{children}</main>
      <footer className="footer">
        <div className="footer__inner">
          <p className="footer__saying">Salads aren’t just for summer.</p>
          <div className="footer__cols">
            <div>
              <h2>Where</h2>
              <address>{CAFE.street}<br />{CAFE.town} {CAFE.postcode}</address>
              <p><a href={tel(cafe.phone)}>{cafe.phone}</a></p>
              {cafe.email ? <p><a href={`mailto:${cafe.email}`}>{cafe.email}</a></p> : null}
              <p><a href={CAFE.instagram}>Instagram {CAFE.instagramHandle}</a></p>
            </div>
            <div>
              <h2>When</h2>
              <p>{HOURS_LINE}</p>
              <OpenStatus />
            </div>
            <div>
              <h2>What</h2>
              <ul>
                {NAV.map(([to, label]) => <li key={to}><Link to={to}>{label}</Link></li>)}
                <li><Link to="/policies">Ordering terms and privacy</Link></li>
              </ul>
            </div>
          </div>
          {live ? <p className="footer__small">{[`© ${cafe.legalName}, trading as ${CAFE.name}.`, ...businessLines(cafe)].join(' ')}</p> : <p className="footer__small">An unofficial demo. Not affiliated with Saladoux. Prices, phone number and collection limits are placeholders.</p>}
        </div>
      </footer>
    </div>
  )
}
