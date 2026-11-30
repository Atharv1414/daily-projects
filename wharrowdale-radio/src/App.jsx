import { Footer, Header } from './components/Layout.jsx'
import { useMyWeek } from './lib/hooks.js'
import { RouterProvider, matchPath, useRouter } from './lib/router.jsx'
import GetInvolvedPage from './pages/GetInvolvedPage.jsx'
import HomePage from './pages/HomePage.jsx'
import MyWeekPage from './pages/MyWeekPage.jsx'
import PromisesPage from './pages/PromisesPage.jsx'
import SchedulePage from './pages/SchedulePage.jsx'
import { NotFoundPage, ShowPage, ShowsPage } from './pages/ShowsPages.jsx'

function Routes() {
  const { path } = useRouter()
  const myWeek = useMyWeek()
  const clean = path.replace(/\/+$/, '') || '/'
  const show = matchPath('/shows/:slug', clean)
  if (clean === '/') return <HomePage />
  if (clean === '/schedule') return <SchedulePage myWeek={myWeek} />
  if (clean === '/shows') return <ShowsPage myWeek={myWeek} />
  if (show) return <ShowPage key={show.slug} slug={show.slug} myWeek={myWeek} />
  if (clean === '/my-week') return <MyWeekPage myWeek={myWeek} />
  if (clean === '/promises') return <PromisesPage />
  if (clean === '/get-involved') return <GetInvolvedPage />
  return <NotFoundPage />
}

export default function App() {
  return (
    <RouterProvider>
      <Header />
      <Routes />
      <Footer />
    </RouterProvider>
  )
}
