import { useEffect, useRef } from 'react'
import { BasketProvider } from './components/Basket.jsx'
import { Footer, Header } from './components/Layout.jsx'
import { match, useRoute } from './lib/router.js'
import Basket from './pages/Basket.jsx'
import Calculator from './pages/Calculator.jsx'
import Checkout from './pages/Checkout.jsx'
import Colour from './pages/Colour.jsx'
import Colours from './pages/Colours.jsx'
import Home from './pages/Home.jsx'
import LightCheck from './pages/LightCheck.jsx'
import NotFound from './pages/NotFound.jsx'

const ROUTES = [
  ['/', Home, 'Paint for the light you actually have'],
  ['/colours', Colours, 'The colour card'],
  ['/colour/:slug', Colour, null],
  ['/light', LightCheck, 'Light check'],
  ['/calculator', Calculator, 'How much paint do I need?'],
  ['/basket', Basket, 'Your basket'],
  ['/checkout', Checkout, 'Checkout'],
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
    if (title) document.title = `${title} · Fennick Paint Works`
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

export default function App({ initialBasket }) {
  return (
    <BasketProvider initial={initialBasket}>
      <Site />
    </BasketProvider>
  )
}
