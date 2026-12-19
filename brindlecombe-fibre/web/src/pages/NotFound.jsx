import { Link } from '../lib/router.jsx'

export default function NotFound() {
  return (
    <div className="page-head">
      <h1 tabIndex={-1}>This page has no signal</h1>
      <p className="lede">The address you followed is not part of the site.</p>
      <p>
        <Link to="/">Go to the town map</Link> or <Link to="/check">check your address</Link>.
      </p>
    </div>
  )
}
