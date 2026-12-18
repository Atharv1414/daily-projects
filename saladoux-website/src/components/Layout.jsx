import { useEffect, useState } from 'react'
import { totals } from '../lib/basket.js'
import { CAFE, SAMPLE_CONTENT, UNOFFICIAL } from '../lib/cafe.js'
import { clock, DAY_NAMES, status, WEEK } from '../lib/hours.js'
import { useBasket } from '../lib/store.js'
import ClickSpark from './bits/ClickSpark.jsx'
import Logo from './Logo.jsx'

export const NAV = [
  ['/menu', 'Menu'],
  ['/build', 'Build a bowl'],
  ['/lunch-plans', 'Lunch plans'],
  ['/visit', 'Find us'],
  ['/about', 'About'],
]

export const tel = (phone) => `tel:+44${phone.replace(/\s/g, '').slice(1)}`

export function useOpenStatus() {
  const [s, setS] = useState(() => status())
  useEffect(() => {
    const t = setInterval(() => setS(status()), 60_000)
    return () => clearInterval(t)
  }, [])
  return s
}

export function OpenStatus() {
  const open = useOpenStatus()
  return (
    <p className={`status status--${open.open ? 'open' : 'closed'}`}>
      <span className="status__dot" aria-hidden="true" />
      {open.label}
    </p>
  )
}

export default function Layout({ path, children }) {
  const count = totals(useBasket()).count
  const [menu, setMenu] = useState(false)
  const section = `/${path.split('/')[1]}`

  useEffect(() => setMenu(false), [path])

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      {UNOFFICIAL || SAMPLE_CONTENT ? (
        <aside className="concept" aria-label="About this website">
          <p>Unofficial concept website, not run by Saladoux. Prices are samples and the phone and WhatsApp details are placeholders, so please don&rsquo;t order here.</p>
        </aside>
      ) : null}
      <header className="site-header">
        <div className="site-header__inner">
          <a className="brand" href="#/">
            <Logo />
            <span className="brand__text">
              <span className="brand__name">Saladoux</span>
              <span className="brand__sub">{CAFE.tagline}</span>
            </span>
          </a>
          <button type="button" className="menu-toggle" aria-expanded={menu} aria-controls="site-nav" onClick={() => setMenu((m) => !m)}>
            <span className="menu-toggle__bars" aria-hidden="true" />
            Menu
          </button>
          <nav id="site-nav" className={`site-nav${menu ? ' site-nav--open' : ''}`} aria-label="Main">
            <ul>
              {NAV.map(([href, label]) => (
                <li key={href}>
                  <a href={`#${href}`} aria-current={section === href ? 'page' : undefined}>{label}</a>
                </li>
              ))}
            </ul>
          </nav>
          <a className="basket-link" href="#/basket" aria-current={path === '/basket' ? 'page' : undefined}>
            <span className="basket-link__label">Order</span>
            <span className="basket-link__count" aria-label={`${count} ${count === 1 ? 'item' : 'items'}`}>{count}</span>
          </a>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <ClickSpark>{children}</ClickSpark>
      </main>
      <footer className="site-footer">
        <div className="site-footer__inner">
          <div>
            <Logo />
            <p className="site-footer__name">Saladoux</p>
            <p className="site-footer__tagline">{CAFE.tagline}</p>
            <address>
              {CAFE.street}<br />{CAFE.town} {CAFE.postcode}<br />
              <a href={tel(CAFE.phone)}>{CAFE.phone}</a>
            </address>
            <p className="site-footer__services">{CAFE.services.join(' · ')}</p>
            <ul className="site-footer__social">
              <li><a href={CAFE.whatsapp}>WhatsApp for pre-orders</a></li>
              <li><a href={CAFE.instagram}>Instagram {CAFE.instagramHandle}</a></li>
            </ul>
          </div>
          <div>
            <h2 className="site-footer__heading">Opening hours</h2>
            <OpenStatus />
            <dl className="hours-mini">
              {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                <div key={d}><dt>{DAY_NAMES[d].slice(0, 3)}</dt><dd>{WEEK[d] ? `${clock(WEEK[d][0])} to ${clock(WEEK[d][1])}` : 'Closed'}</dd></div>
              ))}
            </dl>
          </div>
          <div>
            <h2 className="site-footer__heading">Explore</h2>
            <ul className="site-footer__links">
              {NAV.map(([href, label]) => <li key={href}><a href={`#${href}`}>{label}</a></li>)}
            </ul>
          </div>
        </div>
        <p className="site-footer__small">Unofficial concept website, not made by or for Saladoux, 27 Paris Street, Exeter. Contact details are placeholders, nothing you enter leaves your browser, and no payment is taken.</p>
      </footer>
    </>
  )
}
