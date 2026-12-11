import { usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'

const fmtRun = (h = 0) => {
  if (!h || h <= 0) return '0m'
  const sec = Math.round(h * 3600)
  if (sec < 60) return `${sec}s`
  if (h < 1) return `${(h * 60).toFixed(1)}m`
  return `${h.toFixed(2)}h`
}

const Dev = ({ label, on, hrs, idle }) => (
  <div className="row">
    <span>{label}</span>
    <span>
      <span className="muted" style={{ fontSize: 12, marginRight: 8 }}>
        {fmtRun(hrs)}{idle > 0 ? ` (${fmtRun(idle)} idle)` : ''}
      </span>
      <span className={on ? 'pill-on' : 'pill-off'}>{on ? 'ON' : 'off'}</span>
    </span>
  </div>
)

export default function Overview() {
  const { data: rooms, error, reload } = usePoll('/rooms', 2000)
  const { data: insights } = usePoll('/insights', 4000)
  if (error) return <ErrorBanner title="Failed to load rooms" message={error} onRetry={reload} />
  if (!rooms) return <Loading text="Loading campus overview…" />

  const total = rooms.reduce((s, r) => s + (r.kw_now || 0), 0)
  const anyLive = rooms.some((r) => r.has_data)
  const occ = insights?.occupancy
  const wx = insights?.weather
  const eq = insights?.equipment_hours
  const classes = insights?.timetable_today || []

  return (
    <>
      <h2>
        Campus overview <span className="muted" style={{ fontSize: 14 }}>· live load {total.toFixed(2)} kW</span>
      </h2>

      {!anyLive && (
        <div style={{ marginBottom: 14 }}>
          <EmptyState
            title="Waiting for live sensor readings"
            hint="Start Packet Tracer or run fake_sensor.py (run.bat demo) to stream room occupancy, temperature, and power."
          />
        </div>
      )}

      {insights && (
        <div className="grid" style={{ marginBottom: 14 }}>
          <div className="card">
            <div className="muted" style={{ fontSize: 12 }}>OCCUPANCY</div>
            <div className="stat" style={{ fontSize: 22 }}>
              {occ.occupied} / {occ.total} <small>occupied</small>
            </div>
            <div className="muted" style={{ fontSize: 13 }}>
              {occ.empty} empty · {occ.no_data} waiting
            </div>
          </div>
          <div className="card">
            <div className="muted" style={{ fontSize: 12 }}>OUTSIDE WEATHER</div>
            <div className="stat" style={{ fontSize: 22 }}>
              {wx.outside_c.toFixed(1)} °C
            </div>
            <div className="muted" style={{ fontSize: 13 }}>
              Simulated ({wx.time_label})
            </div>
          </div>
          <div className="card">
            <div className="muted" style={{ fontSize: 12 }}>EQUIPMENT RUNNING TIME</div>
            <div style={{ fontSize: 14, fontWeight: 600, marginTop: 4 }}>
              AC {fmtRun(eq.total.ac)} · Fan {fmtRun(eq.total.fan)} · Light {fmtRun(eq.total.light)}
            </div>
            <div className="muted" style={{ fontSize: 13, marginTop: 4 }}>
              Idle: AC {fmtRun(eq.idle.ac)} · Fan {fmtRun(eq.idle.fan)} · Light {fmtRun(eq.idle.light)}
            </div>
          </div>
        </div>
      )}

      <div className="grid">
        {rooms.map((r) => (
          <div className="card" key={r.room_id}>
            <h3>
              <span>{r.name}</span>
              <span className="inline" style={{ gap: 4 }}>
                {r.wastage_count >= 2 && (
                  <span className="badge b-replay" title="Frequently left on">{r.wastage_count}x waste</span>
                )}
                <span className={`badge ${r.has_data ? (r.motion ? 'b-on' : 'b-grey') : 'b-grey'}`}>
                  {r.has_data ? (r.motion ? 'Occupied' : 'Empty') : 'No data'}
                </span>
              </span>
            </h3>
            {r.schedule && (
              <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                {r.schedule.busy ? 'In class: ' : 'Schedule: '}{r.schedule.note}
              </div>
            )}
            {r.has_data ? (
              <>
                <div className="row"><span>Temperature</span><span>{r.temperature.toFixed(1)} °C</span></div>
                <Dev label="Light" on={r.light_on} hrs={r.running_hours?.light} idle={r.idle_hours?.light} />
                <Dev label="Fan" on={r.fan_on} hrs={r.running_hours?.fan} idle={r.idle_hours?.fan} />
                <Dev label="AC" on={r.ac_on} hrs={r.running_hours?.ac} idle={r.idle_hours?.ac} />
                <div className="row"><b>Power now</b><b>{r.kw_now.toFixed(2)} kW</b></div>
              </>
            ) : (
              <p className="muted" style={{ margin: '6px 0 0' }}>Waiting for the first reading…</p>
            )}
          </div>
        ))}
      </div>

      {classes.length > 0 && (
        <>
          <h2 style={{ marginTop: 24 }}>Today&apos;s timetable <span className="muted" style={{ fontSize: 13 }}>(simulated CSV)</span></h2>
          <div className="card table-wrap">
            <table>
              <thead><tr><th>Room</th><th>Subject</th><th>Time</th><th>Status</th></tr></thead>
              <tbody>
                {classes.map((c, idx) => (
                  <tr key={`${c.room_id}-${c.start}-${idx}`}>
                    <td>{c.room_name}</td>
                    <td>{c.subject}</td>
                    <td>{c.start}–{c.end}</td>
                    <td>
                      <span className={`badge ${c.status === 'running' ? 'b-on' : c.status === 'starting_soon' ? 'b-replay' : 'b-grey'}`}>
                        {c.status.replace('_', ' ')}
                      </span>
                    </td>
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
