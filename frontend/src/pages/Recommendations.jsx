import { useState } from 'react'
import { BrainCircuit, ShieldCheck } from 'lucide-react'
import { post, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, PageHead, Loading } from '../Feedback.jsx'
import { MotionCard } from '../motion.jsx'

export default function Recommendations() {
  const { data: recs, error, reload } = usePoll('/recommendations', 2000)
  const { data: insights } = usePoll('/insights', 4000)
  const { data: ml } = usePoll('/api/ml/summary', 15000)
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
      <PageHead label="Nothing switches off without you" title="Approvals"
        badge={pending.length > 0 && <span className="badge b-replay">{pending.length} waiting</span>} />

      {patterns.length > 0 && (
        <MotionCard style={{ marginBottom: 16 }}>
          <h3 style={{ marginBottom: 6 }}>Smart patterns (from history &amp; timetable)</h3>
          {patterns.map((p, i) => (
            <div key={i} style={{ padding: '4px 0', fontSize: 14 }}>
              <span className="badge b-replay" style={{ marginRight: 8 }}>
                {p.type === 'after_class' ? 'After class' : 'Repeat pattern'}
              </span>
              <b>{p.message}</b> <span className="muted">{p.suggestion}</span>
            </div>
          ))}
        </MotionCard>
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

      {ml?.available && ml.recommendations?.length > 0 && (
        <>
          <h2 style={{ marginTop: 28 }}>
            <span className="inline" style={{ gap: 8 }}>
              <BrainCircuit size={18} /> Building-level ML recommendations
              <span className="badge b-ai">Person 3 · {ml.model_training_building}</span>
            </span>
          </h2>
          <div className="ai-note section">
            <ShieldCheck size={14} style={{ flexShrink: 0, marginTop: 1 }} />
            <span>Advisory analysis from <code>analyze_building</code> (estimated opportunity, not verified savings). Device execution always requires administrator approval above.</span>
          </div>
          <div className="grid">
            {ml.recommendations.map((mr, i) => (
              <div className="card" key={`ml-${i}`}>
                <h3>
                  <span>#{mr.priority_rank} · {mr.rule}</span>
                  <span className={`badge ${mr.severity === 'High' ? 'b-off' : 'b-replay'}`}>{mr.severity}</span>
                </h3>
                <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>{mr.when} ({mr.hours} h)</div>
                <div className="row"><span>Excess</span><b>{mr.excess_kwh} kWh</b></div>
                <div className="row"><span>Est. cost</span><b style={{ color: 'var(--savings)' }}>₹ {mr.est_cost_rs}</b></div>
                <div className="row"><span>Est. CO₂</span><b>{mr.est_co2_kg} kg</b></div>
                <p className="muted" style={{ fontSize: 12.5, marginBottom: 6 }}>{mr.reason}</p>
                <p style={{ fontSize: 12.5, margin: 0 }}><b>Advice:</b> {mr.action}</p>
              </div>
            ))}
          </div>
        </>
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
