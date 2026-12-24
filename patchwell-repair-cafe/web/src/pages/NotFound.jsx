import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <section className="page page--narrow">
      <h1>This page has a bit missing</h1>
      <p className="lede">The address doesn&rsquo;t match anything we have. It may have been typed wrong.</p>
      <p><Link className="button" to="/">Back to the front page</Link></p>
    </section>
  )
}
