export function ErrorBanner({ title = 'Could not load data', message, onRetry }) {
  return (
    <div className="error-banner" role="alert">
      <div>
        <strong>{title}</strong>
        {message && <div className="muted" style={{ fontSize: 13 }}>{message}</div>}
      </div>
      {onRetry && (
        <button className="btn no" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, hint, action }) {
  return (
    <div className="card empty-state">
      <strong>{title}</strong>
      {hint && <p className="muted" style={{ margin: '0 0 10px', fontSize: 14 }}>{hint}</p>}
      {action}
    </div>
  )
}

export function Loading({ text = 'Loading…' }) {
  return (
    <div className="card">
      <p className="muted" style={{ margin: 0 }}>{text}</p>
    </div>
  )
}
