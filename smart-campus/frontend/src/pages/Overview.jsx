import { usePoll } from '../api.js'

const Dev = ({ label, on }) => (
  <div className="row">
    <span>{label}</span>
    <span className={on ? 'pill-on' : 'pill-off'}>{on ? 'ON' : 'off'}</span>
  </div>
)

export default function Overview() {
  const { data: rooms, error } = usePoll('/rooms', 2000)
  if (error) return <p className="err">{error}</p>
  if (!rooms) return <p className="muted">Loading…</p>
  const total = rooms.reduce((s, r) => s + (r.kw_now || 0), 0)
  return (
    <>
      <h2>
        Rooms <span className="muted" style={{ fontSize: 14 }}>· total load {total.toFixed(2)} kW</span>
      </h2>
      <div className="grid">
        {rooms.map((r) => (
          <div className="card" key={r.room_id}>
            <h3>
              {r.name}
              <span className={`badge ${r.has_data ? (r.motion ? 'b-on' : 'b-grey') : 'b-grey'}`}>
                {r.has_data ? (r.motion ? 'Occupied' : 'Empty') : 'No data'}
              </span>
            </h3>
            {r.has_data ? (
              <>
                <div className="row"><span>Temperature</span><span>{r.temperature.toFixed(1)} °C</span></div>
                <Dev label="Light" on={r.light_on} />
                <Dev label="Fan" on={r.fan_on} />
                <Dev label="AC" on={r.ac_on} />
                <div className="row"><b>Power now</b><b>{r.kw_now.toFixed(2)} kW</b></div>
              </>
            ) : (
              <p className="muted">Waiting for the first reading…</p>
            )}
          </div>
        ))}
      </div>
    </>
  )
}
