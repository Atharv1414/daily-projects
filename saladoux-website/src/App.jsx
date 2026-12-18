import { useEffect, useRef } from 'react'
import Layout from './components/Layout.jsx'
import { CAFE } from './lib/cafe.js'
import { match, useRoute } from './lib/router.js'
import About from './pages/About.jsx'
import Basket from './pages/Basket.jsx'
import Build from './pages/Build.jsx'
import Home from './pages/Home.jsx'
import Menu from './pages/Menu.jsx'
import NotFound from './pages/NotFound.jsx'
import Order from './pages/Order.jsx'
import Plans from './pages/Plans.jsx'
import Visit from './pages/Visit.jsx'

const ROUTES = [
  ['/', Home, null],
  ['/menu', Menu, 'Menu'],
  ['/build', Build, 'Build a bowl'],
  ['/lunch-plans', Plans, 'Lunch plans'],
  ['/visit', Visit, 'Find us'],
  ['/about', About, 'About'],
  ['/basket', Basket, 'Your order'],
  ['/order', Order, 'Order placed'],
]

/** Finds the page for a path: [Component, title, params]. */
export function resolve(path) {
  for (const [pattern, Page, title] of ROUTES) {
    const params = match(pattern, path)
    if (params) return [Page, title, params]
  }
  return [NotFound, 'Page not found', {}]
}

export default function App() {
  const { path, query } = useRoute()
  const [Page, title, params] = resolve(path)
  const first = useRef(true)

  useEffect(() => {
    document.title = title ? `${title} · ${CAFE.name}, Paris Street, Exeter` : `${CAFE.name} · Salad bar on Paris Street, Exeter`
    if (first.current) {
      first.current = false
      return
    }
    window.scrollTo(0, 0)
    document.querySelector('h1')?.focus({ preventScroll: true })
  }, [path, title])

  return (
    <Layout path={path}>
      <Page key={path} params={params} query={query} />
    </Layout>
  )
}
