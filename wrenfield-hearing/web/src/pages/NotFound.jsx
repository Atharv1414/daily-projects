import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <header className="page-head">
      <h1>Pardon?</h1>
      <p>We don’t have a page at that address. <Link to="/">Go to the front page</Link> or <Link to="/book">book a visit</Link>.</p>
    </header>
  )
}
