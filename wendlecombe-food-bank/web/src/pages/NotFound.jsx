import { Page } from '../components/Layout.jsx'
import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <Page title="That shelf is empty" kicker="Page not found" lede="We could not find the page you asked for.">
      <p>
        Try the <Link to="/">home page</Link>, or <Link to="/help">find out how to get help</Link>.
      </p>
    </Page>
  )
}
