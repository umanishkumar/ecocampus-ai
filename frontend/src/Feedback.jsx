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

export function PageHead({ label, title, badge, children }) {
  return (
    <div className="page-head">
      <div>
        <div className="micro-label">{label}</div>
        <h2>{title} {badge}</h2>
      </div>
      {children && <div className="inline">{children}</div>}
    </div>
  )
}

export function Segmented({ label, options, value, onChange }) {
  return (
    <div className="segmented" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" className={value === v ? 'on' : ''} aria-pressed={value === v} onClick={() => onChange(v)}>
          {text}
        </button>
      ))}
    </div>
  )
}

export function Stat({ label, value, unit, tone }) {
  return (
    <div className="card">
      <div className="stat" style={{ color: tone }}>{value} {unit && <small>{unit}</small>}</div>
      <span className="muted">{label}</span>
    </div>
  )
}