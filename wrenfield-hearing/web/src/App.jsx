import { useEffect, useRef } from 'react'
import Layout from './components/Layout.jsx'
import Book from './pages/Book.jsx'
import Clinic from './pages/Clinic.jsx'
import Home from './pages/Home.jsx'
import Listen from './pages/Listen.jsx'
import NotFound from './pages/NotFound.jsx'
import Services from './pages/Services.jsx'
import Visit from './pages/Visit.jsx'
import { useLocation } from './router.jsx'

const PAGES = {
  '/': [Home, 'Wrenfield Hearing'],
  '/listen': [Listen, 'Read your chart'],
  '/services': [Services, 'Visits and prices'],
  '/clinic': [Clinic, 'The clinic'],
  '/book': [Book, 'Book a visit'],
  '/visits': [Visit, 'Your visit'],
}

export default function App() {
  const { path } = useLocation()
  const visit = /^\/visits\/([A-Za-z0-9]{8})\/?$/.exec(path)
  const [Page, title] = visit ? [Visit, 'Your visit'] : (PAGES[path.replace(/(.)\/$/, '$1')] ?? [NotFound, 'Page not found'])
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = path === '/' ? title : `${title} · Wrenfield Hearing`
    // After following a link, start at the top and tell screen readers the page has changed.
    if (first.current) first.current = false
    else {
      window.scrollTo(0, 0)
      main.current?.focus({ preventScroll: true })
    }
  }, [path, title])

  return (
    <Layout path={path} mainRef={main}>
      <Page key={path} reference={visit?.[1].toUpperCase()} />
    </Layout>
  )
}
