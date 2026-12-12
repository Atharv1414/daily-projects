import { Link } from '../lib/router.jsx'

export default function NotFound() {
  return (
    <div className="page-head not-found">
      <p className="eyebrow">404</p>
      <h1 tabIndex={-1}>That street is not on our map</h1>
      <p>
        The page may have moved. You can <Link to="/send">get a price</Link>, <Link to="/track">track a parcel</Link> or
        go back to the <Link to="/">home page</Link>.
      </p>
    </div>
  )
}
