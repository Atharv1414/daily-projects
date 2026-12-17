import { useEffect } from 'react'
import Layout from './components/Layout.jsx'
import Desk from './pages/Desk.jsx'
import Home from './pages/Home.jsx'
import NotFound from './pages/NotFound.jsx'
import Read from './pages/Read.jsx'
import Status from './pages/Status.jsx'
import Submit from './pages/Submit.jsx'
import { useLocation } from './router.jsx'

const ROUTES = {
  '/': { page: Home, title: 'Saltmarsh Press: open submissions' },
  '/submit': { page: Submit, title: 'Submit your opening pages · Saltmarsh Press' },
  '/status': { page: Status, title: 'Check a submission · Saltmarsh Press' },
  '/read': { page: Read, title: 'The reading desk · Saltmarsh Press' },
  '/desk': { page: Desk, title: 'The editor’s desk · Saltmarsh Press' },
}

export default function App() {
  const { path } = useLocation()
  const route = ROUTES[path.replace(/\/+$/, '') || '/']
  const Page = route?.page ?? NotFound
  useEffect(() => {
    document.title = route?.title ?? 'Page not found · Saltmarsh Press'
  }, [route])
  return (
    <Layout>
      <Page />
    </Layout>
  )
}
