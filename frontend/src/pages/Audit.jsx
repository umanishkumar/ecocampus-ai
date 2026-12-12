import { useState } from 'react'
import { BASE, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, PageHead, Segmented, Loading } from '../Feedback.jsx'

export default function Audit() {
  const [filter, setFilter] = useState('all')
  const { data: rooms } = usePoll('/rooms', 10000)
  const { data: cmds, error, reload } = usePoll('/commands', 2000)
  if (error) return <ErrorBanner title="Failed to load audit log" message={error} onRetry={reload} />
  if (!cmds) return <Loading text="Loading audit log…" />

  const names = Object.fromEntries((rooms || []).map((r) => [r.room_id, r.name]))
  const statuses = [...new Set(cmds.map((c) => c.status))]
  const shown = filter === 'all' ? cmds : cmds.filter((c) => c.status === filter)
  const text = (v) => v.replace('_', ' ')

  return (
    <>
      <PageHead label="Every command, who approved it, what happened" title="Audit log">
        <a className="btn outline" href={`${BASE}/report/esg.csv`}>Download CSV report</a>
      </PageHead>
      {statuses.length > 0 && (
        <div className="section">
          <Segmented label="Filter by status" value={filter} onChange={setFilter}
            options={[['all', `All ${cmds.length}`], ...statuses.map((s) => [s, `${text(s)} ${cmds.filter((c) => c.status === s).length}`])]} />
        </div>
      )}
      {cmds.length === 0 ? (
        <EmptyState
          title="No commands logged yet"
          hint="Every approved, refused, dry-run, and expired command is recorded here with timestamp and approver."
        />
      ) : (
        <div className="card table-wrap">
          <table>
            <thead><tr><th>Time</th><th>Room</th><th>Command</th><th>Status</th><th>Approved by</th><th>Detail</th></tr></thead>
            <tbody>
              {shown.map((c) => (
                <tr key={c.id}>
                  <td>{new Date(c.created_at).toLocaleTimeString()}</td>
                  <td>{names[c.room_id] || `Room ${c.room_id}`}</td>
                  <td>{c.device} → {c.action}</td>
                  <td>
                    <span className={`badge ${
                      c.status === 'refused' || c.status === 'failed' ? 'b-off'
                        : c.status === 'sent' ? 'b-on' : 'b-grey'
                    }`}>
                      {text(c.status)}
                    </span>
                  </td>
                  <td>{c.approved_by}</td>
                  <td className="muted">{c.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}