/**
 * A paint chip: a strip of colour with the name and number printed on the card below it, as on a shop stand.
 * The text sits on the card rather than on the paint because some mid tones are too close to both black and
 * white for small text to stay readable.
 */
export default function Chip({ colour, href, size = 'md', caption }) {
  const body = (
    <>
      <span className="chip__swatch" style={{ background: colour.hex }} aria-hidden="true" />
      <span className="chip__label">
        <span className="chip__name">{colour.name}</span>
        <span className="chip__meta">{caption ?? `${colour.number} · LRV ${colour.lrv}`}</span>
      </span>
    </>
  )
  return href ? (
    <a className={`chip chip--${size}`} href={href}>{body}</a>
  ) : (
    <div className={`chip chip--${size}`}>{body}</div>
  )
}
