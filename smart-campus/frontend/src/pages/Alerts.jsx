import { usePoll } from '../api.js'

export default function Alerts() {
  const { data: alerts, error } = usePoll('/alerts', 2000)
  if (error) return <p className="err">{error}</p>
  if (!alerts) return <p className="muted">Loading…</p>
  return (
    <>
      <h2>Wastage alerts</h2>
      <div className="card">
        {alerts.length === 0 ? (
          <p className="muted">No alerts yet. Everything looks efficient.</p>
        ) : (
          <table>
            <thead><tr><th>Time</th><th>Alert</th><th>Device</th><th>Status</th></tr></thead>
            <tbody>
              {alerts.map((a) => (
                <tr key={a.id}>
                  <td>{new Date(a.created_at).toLocaleTimeString()}</td>
                  <td>{a.message}</td>
                  <td>{a.device.toUpperCase()}</td>
                  <td><span className={`badge ${a.status === 'open' ? 'b-off' : 'b-grey'}`}>{a.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}
