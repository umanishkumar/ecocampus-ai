import { usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'

const ROOM_NAMES = {
  1: 'Lab 1',
  2: 'Lab 2',
  3: 'Classroom 1',
  4: 'Classroom 2',
  5: 'Library',
}

export default function Audit() {
  const { data: cmds, error, reload } = usePoll('/commands', 2000)
  if (error) return <ErrorBanner title="Failed to load audit log" message={error} onRetry={reload} />
  if (!cmds) return <Loading text="Loading audit log…" />

  return (
    <>
      <h2>Audit log</h2>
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
              {cmds.map((c) => (
                <tr key={c.id}>
                  <td>{new Date(c.created_at).toLocaleTimeString()}</td>
                  <td>{ROOM_NAMES[c.room_id] || `Room ${c.room_id}`}</td>
                  <td>{c.device} → {c.action}</td>
                  <td>
                    <span className={`badge ${
                      c.status === 'refused' || c.status === 'failed' ? 'b-off'
                        : c.status === 'sent' ? 'b-on' : 'b-grey'
                    }`}>
                      {c.status}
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
