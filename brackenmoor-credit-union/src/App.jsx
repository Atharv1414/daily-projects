import { useEffect, useRef } from 'react'
import { Footer, Header } from './components/Layout.jsx'
import { useRoute } from './lib/router.js'
import Borrow from './pages/Borrow.jsx'
import Help from './pages/Help.jsx'
import Home from './pages/Home.jsx'
import Join from './pages/Join.jsx'
import NotFound from './pages/NotFound.jsx'
import Save from './pages/Save.jsx'

const ROUTES = {
  '/': { page: Home, title: 'Fair loans and local savings' },
  '/borrow': { page: Borrow, title: 'Borrow' },
  '/save': { page: Save, title: 'Save' },
  '/join': { page: Join, title: 'Join' },
  '/help': { page: Help, title: 'Help and rates' },
}

export default function App() {
  const { path, query } = useRoute()
  const route = ROUTES[path] ?? { page: NotFound, title: 'Page not found' }
  const Page = route.page
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = `${route.title} · Brackenmoor Credit Union`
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
