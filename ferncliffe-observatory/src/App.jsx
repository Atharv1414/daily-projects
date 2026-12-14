import { useEffect, useRef } from 'react'
import { Footer, Header } from './components/Layout.jsx'
import { NowContext } from './lib/now.js'
import { match, useRoute } from './lib/router.js'
import Book from './pages/Book.jsx'
import Home from './pages/Home.jsx'
import Learn, { Article } from './pages/Learn.jsx'
import NotFound from './pages/NotFound.jsx'
import Schools from './pages/Schools.jsx'
import Sky from './pages/Sky.jsx'
import Visit from './pages/Visit.jsx'

const ROUTES = [
  ['/', Home, 'Public astronomy on the Pennines'],
  ['/sky', Sky, 'The sky tonight'],
  ['/visit', Visit, 'Visit'],
  ['/book/:date', Book, 'Book an evening'],
  ['/schools', Schools, 'School visits'],
  ['/learn', Learn, 'Learn'],
  ['/learn/:slug', Article, 'Learn'],
]

function resolve(path) {
  for (const [pattern, page, title] of ROUTES) {
    const params = match(pattern, path)
    if (params) return { Page: page, params, title }
  }
  return { Page: NotFound, params: {}, title: 'Page not found' }
}

export function Site() {
  const { path, query } = useRoute()
  const { Page, params, title } = resolve(path)
  const main = useRef(null)
  const first = useRef(true)

  useEffect(() => {
    document.title = `${title} · Ferncliffe Moor Observatory`
    if (first.current) first.current = false
    else main.current?.focus()
    window.scrollTo?.(0, 0)
  }, [path, title])

  return (
    <>
      <Header path={path} />
      <main id="main" tabIndex={-1} ref={main}>
        <Page key={path} params={params} query={query} />
      </main>
      <Footer />
    </>
  )
}

export default function App({ now = null }) {
  return (
    <NowContext.Provider value={now}>
      <Site />
    </NowContext.Provider>
  )
}
