import { Page } from '../components/Layout.jsx'
import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <Page title="This drawer is empty" lede="We looked, and there is nothing at this address.">
      <Link to="/seeds" className="button">
        Back to the seed cabinet
      </Link>
    </Page>
  )
}
