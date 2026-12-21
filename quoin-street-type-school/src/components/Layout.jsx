import { useState } from 'react'

const LINKS = [['/bench', 'The bench'], ['/practice', 'Learn the case'], ['/classes', 'Classes'], ['/visit', 'Find us']]

export default function Layout({ path, children }) {
  const [openOn, setOpenOn] = useState(null)
  const open = openOn === path // changing page closes the menu

  return (
    <>
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main').focus() }}>Skip to the page</a>
      <header className="top">
        <a className="top__name" href="#/">
          <svg viewBox="0 0 44 44" aria-hidden="true"><rect width="44" height="44" /><text x="22" y="-9" transform="scale(1 -1)" textAnchor="middle">Q</text></svg>
          <span>Quoin Street <b>Type School</b><span className="visually-hidden">, home</span></span>
        </a>
        <button className="top__menu" type="button" aria-expanded={open} aria-controls="nav" onClick={() => setOpenOn(open ? null : path)}>Menu</button>
        <nav id="nav" className={open ? 'nav is-open' : 'nav'} aria-label="Main">
          {LINKS.map(([to, label]) => <a key={to} href={`#${to}`} aria-current={path === to ? 'page' : undefined}>{label}</a>)}
        </nav>
      </header>
      <main id="main" tabIndex={-1}>{children}</main>
      <footer className="foot">
        <p className="foot__line">Set in Besley, a Clarendon. Robert Besley’s foundry brought out the first one in 1845.</p>
        <p>Quoin Street is not a real school and Orrendale is not a real town. Nothing you type here is sent anywhere. Bookings and best scores stay in this browser.</p>
      </footer>
    </>
  )
}
