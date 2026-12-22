import { useEffect, useRef } from 'react'
import Layout from './components/Layout.jsx'
import { resolve } from './lib/pages.js'
import Build from './pages/Build.jsx'
import Checkout from './pages/Checkout.jsx'
import Home from './pages/Home.jsx'
import Menu from './pages/Menu.jsx'
import NotFound from './pages/NotFound.jsx'
import OrderStatus from './pages/OrderStatus.jsx'
import Owner from './pages/Owner.jsx'
import Pay from './pages/Pay.jsx'
import Policies from './pages/Policies.jsx'
import Visit from './pages/Visit.jsx'
import { RouterProvider, useRouter } from './router.jsx'
import { ShopProvider } from './shop.jsx'

const VIEWS = { home: Home, menu: Menu, build: Build, visit: Visit, policies: Policies, checkout: Checkout, status: OrderStatus, pay: Pay, owner: Owner, missing: NotFound }

function Page() {
  const { path } = useRouter()
  const { page, params } = resolve(path)
  const View = VIEWS[page.id]
  const first = useRef(true)

  useEffect(() => {
    if (first.current) {
      first.current = false
      return
    }
    document.title = page.title
    window.scrollTo(0, 0)
    document.querySelector('h1')?.focus({ preventScroll: true })
  }, [path, page.title])

  return <Layout page={page.id}><View key={path} {...params} /></Layout>
}

export default function App({ url, search, state }) {
  return (
    <RouterProvider url={url} search={search}>
      <ShopProvider initial={state}><Page /></ShopProvider>
    </RouterProvider>
  )
}
