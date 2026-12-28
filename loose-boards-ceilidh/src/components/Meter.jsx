/** Five boards, some of them lit. The words carry the meaning and the boards make it quick to compare. */
export default function Meter({ label, value, low, high }) {
  return (
    <div className="meter">
      <dt>{label}</dt>
      <dd>
        <span className="meter__boards" aria-hidden="true">
          {[1, 2, 3, 4, 5].map((n) => (
            <i key={n} className={n <= value ? 'is-on' : ''} />
          ))}
        </span>
        <span className="visually-hidden">
          {value} out of 5, where 1 is {low} and 5 is {high}
        </span>
      </dd>
    </div>
  )
}
