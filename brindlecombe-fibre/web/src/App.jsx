import { useEffect } from 'react'
import Layout from './components/Layout.jsx'
import { RouterProvider, useRouter } from './lib/router.jsx'
import Area from './pages/Area.jsx'
import Build from './pages/Build.jsx'
import Check from './pages/Check.jsx'
import Home from './pages/Home.jsx'
import HowItWorks from './pages/HowItWorks.jsx'
import NotFound from './pages/NotFound.jsx'

const TITLES = { '/': 'Brindlecombe Fibre', '/check': 'Check your address', '/build': 'Build plan', '/how-it-works': 'How it works' }

function Routes() {
  const { path } = useRouter()
  const area = /^\/areas\/([A-Za-z]{2}-\d{2})\/?$/.exec(path)
  const title = area ? `${area[1].toUpperCase()} · Brindlecombe Fibre` : `${TITLES[path] ?? 'Not found'}${path === '/' ? '' : ' · Brindlecombe Fibre'}`
  useEffect(() => {
    document.title = title
  }, [title])
  if (path === '/') return <Home />
  if (path === '/check') return <Check />
  if (path === '/build') return <Build />
  if (path === '/how-it-works') return <HowItWorks />
  if (area) return <Area key={area[1]} code={area[1].toUpperCase()} />
  return <NotFound />
}

export default function App() {
  return (
    <RouterProvider>
      <Layout>
        <Routes />
      </Layout>
    </RouterProvider>
  )
}
