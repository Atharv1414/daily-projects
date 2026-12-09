export default function NotFound() {
  return (
    <div className="pagehead notfound">
      <p className="eyebrow">Off route</p>
      <h1>That page has been stripped from the wall.</h1>
      <p className="lede">Like an old problem, it is gone. Try the wall map or book a session instead.</p>
      <div className="actions">
        <a className="button button--primary" href="#/wall">
          See the wall
        </a>
        <a className="button" href="#/">
          Back to the start
        </a>
      </div>
    </div>
  )
}
