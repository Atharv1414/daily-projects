export default function SaveButton({ show, myWeek, compact = false }) {
  const saved = myWeek.has(show.slug)
  return (
    <button
      type="button"
      className={saved ? 'save save--on' : 'save'}
      aria-pressed={saved}
      onClick={() => myWeek.toggle(show.slug)}
      aria-label={compact ? `${saved ? 'Remove' : 'Add'} ${show.name} ${saved ? 'from' : 'to'} my week` : undefined}
    >
      <svg viewBox="0 0 20 20" aria-hidden="true" className="save__icon">
        <path d="M10 2 v16 M2 10 h16" className={saved ? 'save__plus save__plus--hidden' : 'save__plus'} />
        <path d="M3 10 l5 5 l9 -10" className={saved ? 'save__tick' : 'save__tick save__tick--hidden'} />
      </svg>
      {!compact && <span>{saved ? 'In my week' : 'Add to my week'}</span>}
    </button>
  )
}
