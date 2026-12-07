export default function NotFound() {
  return (
    <div className="page page--missing">
      <h1>That page is not in our ledger.</h1>
      <p>The link may be old or mistyped. Try one of these instead:</p>
      <ul>
        <li><a href="#/borrow">Work out what a loan costs</a></li>
        <li><a href="#/save">Plan a savings jar</a></li>
        <li><a href="#/">Back to the home page</a></li>
      </ul>
    </div>
  )
}
