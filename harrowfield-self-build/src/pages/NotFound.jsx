export default function NotFound() {
  return (
    <section className="page narrow">
      <h1 tabIndex={-1}>Sheet not found</h1>
      <p className="lede">There's no page at this address. It may be a plot number that doesn't exist; the site has plots 1 to 14.</p>
      <p><a className="button" href="#/plots">See all plots</a></p>
    </section>
  )
}
