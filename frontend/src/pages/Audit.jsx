import { usePoll } from '../api.js'

export default function Audit() {
  const { data: cmds, error } = usePoll('/commands', 2000)
  if (error) return <p className="err">{error}</p>
  if (!cmds) return <p className="muted">Loading…</p>
  return (
    <>
      <h2>Audit log</h2>
      <div className="card">
        {cmds.length === 0 ? <p className="muted">No commands yet.</p> : (
          <table>
            <thead><tr><th>Time</th><th>Room</th><th>Command</th><th>Status</th><th>Approved by</th><th>Detail</th></tr></thead>
            <tbody>
              {cmds.map((c) => (
                <tr key={c.id}>
                  <td>{new Date(c.created_at).toLocaleTimeString()}</td>
                  <td>{c.room_id}</td>
                  <td>{c.device} → {c.action}</td>
                  <td><span className={`badge ${c.status === 'refused' || c.status === 'failed' ? 'b-off' : 'b-grey'}`}>{c.status}</span></td>
                  <td>{c.approved_by}</td>
                  <td className="muted">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
