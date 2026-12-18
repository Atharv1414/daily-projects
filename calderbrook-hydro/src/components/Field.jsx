/** A labelled input with hint and error wired up for screen readers. */
export function Field({ id, label, hint, error, children }) {
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  return (
    <div className={`field ${error ? 'field--error' : ''}`}>
      <label htmlFor={id} className="field__label">{label}</label>
      {hint && <p id={`${id}-hint`} className="field__hint">{hint}</p>}
      {error && <p id={`${id}-error`} className="field__error">{error}</p>}
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined })}
    </div>
  )
}

export function Check({ id, label, checked, onChange, error }) {
  return (
    <div className={`check ${error ? 'field--error' : ''}`}>
      {error && <p id={`${id}-error`} className="field__error">{error}</p>}
      <input id={id} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} aria-describedby={error ? `${id}-error` : undefined} aria-invalid={error ? true : undefined} />
      <label htmlFor={id}>{label}</label>
    </div>
  )
}

/** The GOV.UK-style error summary: focused on submit, each link jumps to its field. */
export function ErrorSummary({ errors, labels, summaryRef }) {
  const entries = Object.entries(errors)
  if (entries.length === 0) return null
  return (
    <div className="error-summary" role="alert" tabIndex={-1} ref={summaryRef}>
      <h2 className="error-summary__title">There {entries.length === 1 ? 'is a problem' : `are ${entries.length} problems`}</h2>
      <ul>
        {entries.map(([field, message]) => (
          <li key={field}><a href={`#${labels[field] ?? field}`} onClick={(e) => { e.preventDefault(); document.getElementById(labels[field] ?? field)?.focus() }}>{message}</a></li>
        ))}
      </ul>
    </div>
  )
}
