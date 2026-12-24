import { useEffect, useRef } from 'react'
import Layout from './components/Layout.jsx'
import Bench from './pages/Bench.jsx'
import Book from './pages/Book.jsx'
import Home from './pages/Home.jsx'
import Ledger from './pages/Ledger.jsx'
import Mend from './pages/Mend.jsx'
import NotFound from './pages/NotFound.jsx'
import Ticket from './pages/Ticket.jsx'
import { useLocation } from './router.jsx'

const PAGES = {
  '/': [Home, 'Before you bin it, bring it'],
  '/mend': [Mend, "What's broken?"],
  '/book': [Book, 'Book a bench'],
  '/ticket': [Ticket, 'My ticket'],
  '/ledger': [Ledger, 'Fix ledger'],
  '/bench': [Bench, 'On the bench'],
}

export default function App() {
  const { path } = useLocation()
  const [Page, title] = PAGES[path] ?? [NotFound, 'Page not found']
  const first = useRef(true)

  useEffect(() => {
    document.title = `${title} | Patchwell Repair Café`
    if (first.current) {
      first.current = false
      return
    }
    // A new page: start at the top, and put the keyboard and screen reader there too.
    window.scrollTo(0, 0)
    document.getElementById('main')?.focus({ preventScroll: true })
  }, [path, title])

  return (
    <Layout>
      <Page />
    </Layout>
  )
}
