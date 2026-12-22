import { Bowl } from '../art/Dishes.jsx'
import { Link } from '../router.jsx'

export default function NotFound() {
  return (
    <div className="wrap page page--narrow missing">
      <Bowl salads={[]} size={3} />
      <h1 tabIndex={-1}>Nothing in this one</h1>
      <p>That page or order doesn’t exist. If you followed a link to an order, check that you have all of it.</p>
      <p className="actions"><Link className="button" to="/order">Build a bowl</Link><Link className="button button--quiet" to="/">Home</Link></p>
    </div>
  )
}
