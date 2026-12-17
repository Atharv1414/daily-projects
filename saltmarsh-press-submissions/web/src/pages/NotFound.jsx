import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <section className="page page--narrow">
      <p className="eyebrow">404</p>
      <h1>The tide has covered this path</h1>
      <p className="page__lede">There&rsquo;s no page at this address.</p>
      <Link to="/" className="button button--primary">
        Back to the press
      </Link>
    </section>
  )
}
