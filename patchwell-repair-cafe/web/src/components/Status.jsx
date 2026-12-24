/** Loading and failure, for any page that fetches. */
export default function Status({ error, onRetry, children = 'Fetching this from the workshop…' }) {
  if (!error) return <p className="status" role="status">{children}</p>
  return (
    <div className="status status--bad" role="alert">
      <p>{error.message}</p>
      {onRetry && <button type="button" className="button button--quiet" onClick={onRetry}>Try again</button>}
    </div>
  )
}
