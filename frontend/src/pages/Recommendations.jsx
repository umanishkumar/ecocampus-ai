import { useState } from 'react'
import { post, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'

export default function Recommendations() {
  const { data: recs, error, reload } = usePoll('/recommendations', 2000)
  const { data: insights } = usePoll('/insights', 4000)
  const [msg, setMsg] = useState({})   // per-recommendation feedback
  const [busy, setBusy] = useState(null)

  const act = async (id, what) => {
    setBusy(id)
    try {
      const body = what === 'approve'
        ? { recommendation_id: id, approved_by: 'dashboard-admin' }
        : { recommendation_id: id, rejected_by: 'dashboard-admin' }
      const r = await post(`/${what}`, body)
      setMsg((m) => ({ ...m, [id]: { ok: true, text: what === 'approve' ? `Command ${r.status}: ${r.detail}` : 'Rejected' } }))
    } catch (e) {
      setMsg((m) => ({ ...m, [id]: { ok: false, text: e.message } }))
    }
    setBusy(null)
    reload()
  }

  if (error) return <ErrorBanner title="Failed to load recommendations" message={error} onRetry={reload} />
  if (!recs) return <Loading text="Loading recommendations…" />
  const pending = recs.filter((r) => r.status === 'pending')
  const done = recs.filter((r) => r.status !== 'pending')
  const patterns = insights?.smart_suggestions || []

  return (
    <>
      <h2>Recommendations</h2>
      {patterns.length > 0 && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h3 style={{ marginBottom: 6 }}>Smart patterns (from history &amp; timetable)</h3>
          {patterns.map((p, i) => (
            <div key={i} style={{ padding: '4px 0', fontSize: 14 }}>
              <span className="badge b-replay" style={{ marginRight: 8 }}>
                {p.type === 'after_class' ? 'After class' : 'Repeat pattern'}
              </span>
              <b>{p.message}</b> <span className="muted">{p.suggestion}</span>
            </div>
          ))}
        </div>
      )}

      {pending.length === 0 ? (
        <EmptyState
          title="Nothing waiting for approval"
          hint="When an empty room leaves lights, fans, or AC running outside class hours, advice appears here."
        />
      ) : (
        <div className="grid">
          {pending.map((r, idx) => (
            <div className={`card ${idx === 0 ? 'sand' : ''}`} key={r.id}>
              <h3>{r.room_name}: {r.device.toUpperCase()} {r.action}</h3>
              {r.tags && r.tags.length > 0 && (
                <div className="inline" style={{ marginBottom: 6 }}>
                  {r.tags.map((t) => <span key={t} className="badge b-replay">{t}</span>)}
                </div>
              )}
              <div className="row"><span>Energy</span><b>{r.kwh} kWh</b></div>
              <div className="row"><span>Money</span><b style={{ color: 'var(--savings)' }}>₹ {r.rupees}</b></div>
              <div className="row"><span>CO₂</span><b>{r.co2} kg CO₂</b></div>
              <p className="muted" style={{ fontSize: 13 }}>{r.reason}</p>
              <div className="inline">
                <button className="btn ok" disabled={busy === r.id} onClick={() => act(r.id, 'approve')}>Approve and execute</button>
                <button className="btn no" disabled={busy === r.id} onClick={() => act(r.id, 'reject')}>Reject</button>
              </div>
              {msg[r.id] && <div className={msg[r.id].ok ? 'muted' : 'err'}>{msg[r.id].text}</div>}
            </div>
          ))}
        </div>
      )}

      {done.length > 0 && (
        <>
          <h2 style={{ marginTop: 28 }}>History</h2>
          <div className="card table-wrap">
            <table>
              <thead><tr><th>Room</th><th>Device</th><th>₹</th><th>Status</th><th>By</th></tr></thead>
              <tbody>
                {done.map((r) => (
                  <tr key={r.id}>
                    <td>{r.room_name}</td><td>{r.device}</td><td>₹ {r.rupees}</td>
                    <td>{r.status}</td><td>{r.decided_by || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  )
}
