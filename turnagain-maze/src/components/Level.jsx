/** Difficulty as one to five clipped bushes, always with the word beside it for screen readers. */
export default function Level({ level, showName = true }) {
  return (
    <span className="level">
      <svg className="level__bushes" viewBox="0 0 60 12" aria-hidden="true">
        {[1, 2, 3, 4, 5].map((i) => (
          <circle key={i} className={i <= level.level ? 'level__bush level__bush--on' : 'level__bush'} cx={i * 12 - 6} cy="6" r="4.4" />
        ))}
      </svg>
      <span className={showName ? '' : 'visually-hidden'}>{level.name}</span>
    </span>
  )
}
