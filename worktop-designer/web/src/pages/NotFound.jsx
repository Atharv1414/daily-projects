import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <div className="page-head">
      <p className="eyebrow">Error 404</p>
      <h1>That page is an offcut</h1>
      <p className="lede">
        We could not find it. Try the <Link to="/design">worktop designer</Link> or go back to the <Link to="/">home page</Link>.
      </p>
    </div>
  )
}
