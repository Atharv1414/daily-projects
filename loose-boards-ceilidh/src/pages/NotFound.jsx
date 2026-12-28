import { Link } from '../lib/router.jsx'

export default function NotFound() {
  return (
    <div className="page">
      <header className="page__head">
        <h1>You’ve gone the wrong way</h1>
        <p>It happens to everybody in the figure of eight. There is no page at this address.</p>
      </header>
      <p>
        <Link to="/" className="button">
          Back to your place
        </Link>
      </p>
    </div>
  )
}
