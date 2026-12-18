import Bowl from '../components/Bowl.jsx'

export default function NotFound() {
  return (
    <div className="page page--narrow not-found">
      <Bowl salads={[]} slots={4} className="not-found__bowl" />
      <h1 tabIndex={-1}>This bowl is empty</h1>
      <p>That page doesn&rsquo;t exist. Try the <a href="#/">home page</a>, the <a href="#/menu">menu</a> or <a href="#/build">build a bowl</a>.</p>
    </div>
  )
}
