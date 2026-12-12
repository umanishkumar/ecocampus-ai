import { useState } from 'react'
import { usePoll } from '../api.js'
import { EmptyState, ErrorBanner, PageHead, Segmented, Stat, Loading } from '../Feedback.jsx'

export default function Alerts() {
  const [filter, setFilter] = useState('all')
  const { data: alerts, error, reload } = usePoll('/alerts', 2000)
  if (error) return <ErrorBanner title="Failed to load alerts" message={error} onRetry={reload} />
  if (!alerts) return <Loading text="Loading alerts…" />

  const visible = filter === 'all' ? alerts : alerts.filter((a) => a.status === filter)
  const open = alerts.filter((a) => a.status === 'open').length

  return (
    <>
      <PageHead label="Equipment left running" title="Wastage alerts">
        <Segmented label="Filter alerts" value={filter} onChange={setFilter}
          options={[['all', 'All'], ['open', 'Open'], ['resolved', 'Resolved']]} />
      </PageHead>
      <div className="grid section">
        <Stat label="open now" value={open} tone={open ? 'var(--danger)' : 'var(--savings)'} />
        <Stat label="resolved" value={alerts.length - open} />
        <Stat label="recorded (latest 100)" value={alerts.length} />
      </div>
      {visible.length === 0 ? (
        <EmptyState
          title={filter === 'all' ? 'No alerts yet' : `No ${filter} alerts`}
          hint="An alert appears when an empty room leaves equipment running outside class."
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