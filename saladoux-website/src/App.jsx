import { useEffect, useRef } from 'react'
import { reset } from './basket.js'
import Guard from './components/Guard.jsx'
import Layout, { tel } from './components/Layout.jsx'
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
import { ShopProvider, useShop } from './shop.jsx'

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

/** What someone sees if a page crashes. Starting again clears the saved order, in case that is what broke it. */
function Broken() {
  const { phone } = useShop().cafe
  const startAgain = () => {
    reset()
    window.location.assign('/')
  }
  return (
    <main className="wrap page page--narrow">
      <h1>Something went wrong</h1>
      <p>That’s our fault, not yours. If it keeps happening, call us on <a href={tel(phone)}>{phone}</a>.</p>
      <p className="actions">
        <button type="button" className="button" onClick={() => window.location.reload()}>Try again</button>
        <button type="button" className="button button--quiet" onClick={startAgain}>Start a new order</button>
      </p>
    </main>
  )
}

export default function App({ url, search, state }) {
  return (
    <RouterProvider url={url} search={search}>
      <ShopProvider initial={state}><Guard fallback={<Broken />}><Page /></Guard></ShopProvider>
    </RouterProvider>
  )
}
