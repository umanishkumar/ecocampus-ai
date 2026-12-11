import { useState } from 'react'
import { usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'

export default function Alerts() {
  const [filter, setFilter] = useState('all')
  const { data: alerts, error, reload } = usePoll('/alerts', 2000)
  if (error) return <ErrorBanner title="Failed to load alerts" message={error} onRetry={reload} />
  if (!alerts) return <Loading text="Loading alerts…" />

  const visible = filter === 'all' ? alerts : alerts.filter((a) => a.status === filter)

  return (
    <>
      <div className="inline" style={{ justifyContent: 'space-between', marginBottom: 10 }}>
        <h2 style={{ margin: 0 }}>Wastage alerts</h2>
        <div className="inline">
          {['all', 'open', 'resolved'].map((k) => (
            <button
              key={k}
              className={`btn ${filter === k ? 'go' : 'no'}`}
              style={{ padding: '5px 12px', fontSize: 13 }}
              onClick={() => setFilter(k)}
            >
              {k[0].toUpperCase() + k.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          title={filter === 'all' ? 'No alerts yet' : `No ${filter} alerts`}
          hint="Rooms are either occupied, in class, or switched off."
        />
      ) : (
        <div className="card table-wrap">
          <table>
            <thead><tr><th>Time</th><th>Alert</th><th>Device</th><th>Status</th></tr></thead>
            <tbody>
              {visible.map((a) => (
                <tr key={a.id}>
                  <td>{new Date(a.created_at).toLocaleTimeString()}</td>
                  <td>{a.message}</td>
                  <td>{a.device.toUpperCase()}</td>
                  <td><span className={`badge ${a.status === 'open' ? 'b-off' : 'b-grey'}`}>{a.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
