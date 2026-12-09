import { useEffect, useRef } from 'react'
import { Footer, Header } from './components/Layout.jsx'
import { useRoute } from './lib/router.js'
import Book from './pages/Book.jsx'
import Home from './pages/Home.jsx'
import Logbook from './pages/Logbook.jsx'
import NotFound from './pages/NotFound.jsx'
import Visit from './pages/Visit.jsx'
import Wall from './pages/Wall.jsx'

const ROUTES = {
  '/': { page: Home, title: 'Bouldering in an old candle mill' },
  '/wall': { page: Wall, title: 'The wall' },
  '/logbook': { page: Logbook, title: 'Your logbook' },
  '/book': { page: Book, title: 'Book a session' },
  '/visit': { page: Visit, title: 'Prices and visiting' },
}

export default function App() {
  const { path, query } = useRoute()
  const route = ROUTES[path] ?? { page: NotFound, title: 'Page not found' }
  const Page = route.page
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = `${route.title} · Tallowmill Climbing Centre`
    // Move focus to the new page for keyboard and screen-reader users, but not on first load.
    if (first.current) first.current = false
    else main.current?.focus()
    window.scrollTo?.(0, 0)
  }, [path, route.title])

  return (
    <>
      <Header path={path} />
      <main id="main" tabIndex={-1} ref={main}>
        <Page key={path} query={query} />
      </main>
      <Footer />
    </>
  )
}
