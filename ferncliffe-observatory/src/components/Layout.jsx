import { useEffect, useState } from 'react'

const NAV = [
  ['/sky', 'Tonight’s sky'],
  ['/visit', 'Visit'],
  ['/schools', 'Schools'],
  ['/learn', 'Learn'],
]

const THEMES = [
  ['auto', 'Auto'],
  ['light', 'Light'],
  ['dark', 'Dark'],
  ['red', 'Red light'],
]

const THEME_KEY = 'ferncliffe.theme'

export function readTheme() {
  try {
    const t = localStorage.getItem(THEME_KEY)
    return THEMES.some(([k]) => k === t) ? t : 'auto'
  } catch {
    return 'auto'
  }
}

export function applyTheme(theme) {
  if (theme === 'auto') delete document.documentElement.dataset.theme
  else document.documentElement.dataset.theme = theme
}

function ThemeSwitch() {
  const [theme, setTheme] = useState(readTheme)
  useEffect(() => {
    applyTheme(theme)
    try {
      localStorage.setItem(THEME_KEY, theme)
    } catch {
      // private mode: the choice lasts for this visit only
    }
  }, [theme])
  return (
    <fieldset className="theme-switch">
      <legend className="visually-hidden">Colour scheme</legend>
      {THEMES.map(([key, label]) => (
        <label key={key} className="theme-switch__option">
          <input type="radio" name="theme" value={key} checked={theme === key} onChange={() => setTheme(key)} />
          <span>{label}</span>
        </label>
      ))}
    </fieldset>
  )
}

export function Logo() {
  return (
    <svg viewBox="0 0 48 40" aria-hidden="true" className="wordmark__mark">
      <path d="M8 34 V22 a16 16 0 0 1 32 0 V34 Z" className="wordmark__dome" />
      <rect x="21" y="6" width="6" height="22" className="wordmark__slit" />
      <path d="M2 36 Q14 30 24 34 T46 33 V40 H2 Z" className="wordmark__moor" />
      <circle cx="40" cy="7" r="1.6" className="wordmark__star" />
    </svg>
  )
}

export function Header({ path }) {
  const current = (href) => path === href || path.startsWith(`${href}/`) || (href === '/visit' && path.startsWith('/book'))
  return (
    <header className="site-header">
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main')?.focus() }}>
        Skip to content
      </a>
      <div className="site-header__inner page">
        <a className="wordmark" href="#/" aria-label="Ferncliffe Moor Observatory, home">
          <Logo />
          <span>Ferncliffe Moor <em>Observatory</em></span>
        </a>
        <nav aria-label="Main" className="site-nav">
          {NAV.map(([href, label]) => (
            <a key={href} href={`#${href}`} aria-current={current(href) ? 'page' : undefined}>{label}</a>
          ))}
        </nav>
        <ThemeSwitch />
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="site-footer">
      <div className="page site-footer__inner">
        <div>
          <p className="site-footer__name"><Logo /> Ferncliffe Moor Observatory</p>
          <p>Run by volunteers since 1987. Moor Lane, above the reservoir, 53.79° N 2.04° W. Free parking; bring a warm coat whatever the forecast says.</p>
        </div>
        <p className="site-footer__small">
          Ferncliffe Moor Observatory is not a real organisation and Ferncliffe Moor is not a real place. This is a portfolio website:
          there are no telescopes, no tickets are sold and nothing you type is sent anywhere. Bookings are kept in this browser only.
          Sky positions are calculated for the date and time you choose; they are accurate to about a degree.
        </p>
      </div>
    </footer>
  )
}
