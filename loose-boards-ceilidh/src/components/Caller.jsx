import { figureAt } from '../dance/perform.js'

/** What the caller is shouting, with one tick for each bar of music. */
export default function Caller({ performance, bar, children }) {
  const figure = figureAt(performance, bar)
  return (
    <div className="caller">
      <p className="caller__words">
        <span className="visually-hidden">The caller says: </span>
        {figure.say}
      </p>
      <ol className="caller__bars" aria-hidden="true" style={{ '--bars': performance.bars }}>
        {performance.timeline.flatMap((f) =>
          Array.from({ length: f.bars }, (_, i) => (
            <li
              key={f.from + i}
              className={[i === 0 && 'is-first', f.from + i < bar && 'is-done', f.from + i === bar && 'is-now'].filter(Boolean).join(' ')}
            />
          )),
        )}
      </ol>
      {children}
    </div>
  )
}

export function PlayButton({ playing, onClick }) {
  return (
    <button type="button" className="button button--play" onClick={onClick}>
      <svg viewBox="0 0 16 16" aria-hidden="true">
        {playing ? <path d="M3 2h4v12H3zM9 2h4v12H9z" /> : <path d="M3 1.5 14 8 3 14.5z" />}
      </svg>
      {playing ? 'Pause' : 'Play'}
    </button>
  )
}
