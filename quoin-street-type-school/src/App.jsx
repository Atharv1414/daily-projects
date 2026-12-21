import { useEffect, useRef } from 'react'
import Layout from './components/Layout.jsx'
import { useRoute } from './lib/router.js'
import Bench from './pages/Bench.jsx'
import Book from './pages/Book.jsx'
import Classes from './pages/Classes.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import Practice from './pages/Practice.jsx'
import Proof from './pages/Proof.jsx'
import Visit from './pages/Visit.jsx'

const PAGES = {
  '/': [Home, 'Learn letterpress by hand'],
  '/bench': [Bench, 'The bench'],
  '/proof': [Proof, 'Your proof'],
  '/practice': [Practice, 'Learn the case'],
  '/classes': [Classes, 'Classes'],
  '/book': [Book, 'Book a class'],
  '/visit': [Visit, 'Find us'],
}

export default function App() {
  const { path, query } = useRoute()
  const [Page, title] = PAGES[path] ?? [NotFound, 'Page not found']
  const first = useRef(true)

  useEffect(() => {
    document.title = `${title} · Quoin Street Type School`
    if (first.current) {
      first.current = false
      return
    }
    // A new page: start at the top and tell screen readers where they are.
    window.scrollTo(0, 0)
    document.querySelector('h1')?.focus({ preventScroll: true })
  }, [path, title])

  return <Layout path={path}><Page query={query} /></Layout>
}
