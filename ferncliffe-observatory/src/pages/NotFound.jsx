export default function NotFound({ what = 'page' }) {
  return (
    <div className="page not-found">
      <p className="eyebrow">Lost in the dark</p>
      <h1>{what === 'evening' ? 'We are not open that evening' : 'Page not found'}</h1>
      <p className="lede">
        {what === 'evening'
          ? 'Public evenings run on Fridays and Saturdays (not over Christmas and New Year), and only dates still to come can be booked.'
          : 'That address does not match anything on our site. Even Polaris moves a little; this page has moved a lot.'}
      </p>
      <p><a className="button button--primary" href={what === 'evening' ? '#/visit' : '#/'}>{what === 'evening' ? 'See open evenings' : 'Go to the home page'}</a></p>
    </div>
  )
}
