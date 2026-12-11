import { useEffect, useState } from 'react'
import { COLORS, post, usePoll } from '../api.js'
import { ErrorBanner, Loading } from '../Feedback.jsx'

const NORTH_IDS = [1, 2]
const SOUTH_IDS = [3, 4, 5]

function roomState(room, hasAlert) {
  if (!room.has_data) return { cls: 'twin-nodata', label: 'No data', badge: 'b-grey' }
  if (hasAlert) return { cls: 'twin-alert', label: 'Wastage alert', badge: 'b-off' }
  if (room.motion) return { cls: 'twin-occ', label: 'Occupied', badge: 'b-on' }
  return { cls: 'twin-empty', label: 'Empty', badge: 'b-grey' }
}

function matchesTarget(room, target) {
  if (!target) return false
  if (target === 'all') return true
  if (target === 'labs') return room.type === 'lab'
  if (target === 'classrooms') return room.type === 'classroom'
  return false
}

export default function DigitalTwin() {
  const { data: rooms, error, reload } = usePoll('/rooms', 2000)
  const { data: alerts } = usePoll('/alerts?status=open', 2000)
  const { data: insights } = usePoll('/insights', 4000)

  const [selectedId, setSelectedId] = useState(2)
  const [simDevs, setSimDevs] = useState({ light: false, fan: false, ac: false })
  const [simHours, setSimHours] = useState(2)

  const [target, setTarget] = useState('labs')
  const [offHour, setOffHour] = useState(17)
  const [policyRes, setPolicyRes] = useState(null)
  const [policyErr, setPolicyErr] = useState(null)
  const [policyBusy, setPolicyBusy] = useState(false)

  const selectedRoom = rooms?.find((r) => r.room_id === selectedId) || rooms?.[0]

  useEffect(() => {
    if (!selectedRoom) return
    setSimDevs({
      light: Boolean(selectedRoom.light_on),
      fan: Boolean(selectedRoom.fan_on),
      ac: Boolean(selectedRoom.ac_on),
    })
  }, [selectedId, selectedRoom?.has_data])

  if (error) return <ErrorBanner title="Failed to load digital twin" message={error} onRetry={reload} />
  if (!rooms) return <Loading text="Loading campus floor twin…" />

  const byId = Object.fromEntries(rooms.map((r) => [r.room_id, r]))
  const alertRooms = new Set((alerts || []).map((a) => a.room_id))
  const totalKw = rooms.reduce((s, r) => s + (r.kw_now || 0), 0)

  const rates = insights?.rates || {
    device_kw: { light: 0.06, fan: 0.075, ac: 1.5 },
    tariff_rs_per_kwh: 8.0,
    co2_kg_per_kwh: 0.82,
  }

  const liveRoomKw = selectedRoom?.has_data ? (selectedRoom.kw_now || 0) : 0
  const simRoomKw = Number(
    (['light', 'fan', 'ac']
      .filter((d) => simDevs[d])
      .reduce((s, d) => s + (rates.device_kw[d] || 0), 0))
      .toFixed(3)
  )
  const deltaKw = Math.max(0, liveRoomKw - simRoomKw)
  const simSavedKwh = deltaKw * simHours
  const simSavedRs = simSavedKwh * rates.tariff_rs_per_kwh
  const simSavedCo2 = simSavedKwh * rates.co2_kg_per_kwh

  const runPolicy = async () => {
    setPolicyBusy(true)
    try {
      const res = await post('/whatif', { target, off_hour: Number(offHour) })
      setPolicyRes(res)
      setPolicyErr(null)
    } catch (e) {
      setPolicyErr(e.message)
    } finally {
      setPolicyBusy(false)
    }
  }

  const renderTile = (rid) => {
    const r = byId[rid]
    if (!r) return null
    const st = roomState(r, alertRooms.has(rid))
    const isSelected = selectedRoom?.room_id === rid
    const isTargeted = policyRes && matchesTarget(r, target)

    return (
      <button
        key={rid}
        type="button"
        onClick={() => setSelectedId(rid)}
        className={`twin-room ${st.cls}${isSelected ? ' selected' : ''}${isTargeted ? ' targeted' : ''}`}
      >
        <div className="row" style={{ marginBottom: 4 }}>
          <strong>{r.name}</strong>
          <span className={`badge ${st.badge}`}>{st.label}</span>
        </div>
        <div className="muted" style={{ fontSize: 12, marginBottom: 6, textAlign: 'left' }}>
          {r.schedule?.note || r.type}
        </div>
        {r.has_data ? (
          <>
            <div className="row" style={{ fontSize: 13 }}>
              <span>{r.temperature.toFixed(1)} °C</span>
              <b>{r.kw_now.toFixed(2)} kW</b>
            </div>
            <div className="inline" style={{ marginTop: 6, gap: 4 }}>
              {['light', 'fan', 'ac'].map((d) => {
                const on = r[`${d}_on`]
                return (
                  <span key={d} className={`twin-dev ${on ? 'on' : ''}`}>
                    {d.toUpperCase()} {on ? 'ON' : 'off'}
                  </span>
                )
              })}
            </div>
          </>
        ) : (
          <div className="muted" style={{ fontSize: 12, textAlign: 'left' }}>Waiting for reading…</div>
        )}
      </button>
    )
  }

  return (
    <>
      <div className="inline" style={{ justifyContent: 'space-between', marginBottom: 10 }}>
        <h2 style={{ margin: 0 }}>
          Digital twin · D-Block floor view
          <span className="muted" style={{ fontSize: 14, fontWeight: 400 }}> · live {totalKw.toFixed(2)} kW</span>
        </h2>
        <div className="inline" style={{ fontSize: 12 }}>
          <span className="badge b-on">Occupied</span>
          <span className="badge b-off">Wastage alert</span>
          <span className="badge b-grey">Empty / No data</span>
        </div>
      </div>

      <div className="card twin-floor" style={{ marginBottom: 14 }}>
        <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>NORTH WING · LABS</div>
        <div className="twin-wing twin-north">{NORTH_IDS.map(renderTile)}</div>

        <div className="twin-corridor">
          <span>D-BLOCK MAIN CORRIDOR</span>
          <span className="muted">
            {insights ? `Outside ${insights.weather.outside_c.toFixed(1)} °C (Simulated) · ` : ''}
            Click any room to inspect or test device what-if
          </span>
        </div>

        <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>SOUTH WING · CLASSROOMS &amp; LIBRARY</div>
        <div className="twin-wing twin-south">{SOUTH_IDS.map(renderTile)}</div>
      </div>

      <div className="split-grid">
        <div className="card">
          <h3>
            <span>Room simulator: {selectedRoom?.name}</span>
            <span className="badge b-replay">Simulated What-If</span>
          </h3>
          {selectedRoom && (
            <>
              <p className="muted" style={{ fontSize: 13, marginTop: 0 }}>
                Live load: <b>{liveRoomKw.toFixed(2)} kW</b>
                {selectedRoom.schedule ? ` · ${selectedRoom.schedule.note}` : ''}
              </p>
              <div className="inline" style={{ marginBottom: 10 }}>
                {['light', 'fan', 'ac'].map((d) => (
                  <label key={d} className="twin-toggle">
                    <input
                      type="checkbox"
                      checked={simDevs[d]}
                      onChange={(e) => setSimDevs((prev) => ({ ...prev, [d]: e.target.checked }))}
                    />
                    {d.toUpperCase()} ({rates.device_kw[d]} kW)
                  </label>
                ))}
              </div>
              <div className="inline" style={{ marginBottom: 12 }}>
                <span style={{ fontSize: 14 }}>Duration</span>
                <select value={simHours} onChange={(e) => setSimHours(Number(e.target.value))}>
                  {[1, 2, 3, 4, 6, 8].map((h) => <option key={h} value={h}>{h} hr{h > 1 ? 's' : ''}</option>)}
                </select>
                <span className="muted" style={{ fontSize: 13 }}>Simulated load: <b>{simRoomKw.toFixed(2)} kW</b></span>
              </div>
              <div className="compare-grid">
                <div className="compare-box">
                  <div className="muted" style={{ fontSize: 12 }}>POWER REDUCTION</div>
                  <div className="stat" style={{ fontSize: 22 }}>{deltaKw.toFixed(2)} <small>kW</small></div>
                </div>
                <div className="compare-box after">
                  <div className="muted" style={{ fontSize: 12 }}>PROJECTED SAVING ({simHours}h)</div>
                  <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>₹ {simSavedRs.toFixed(1)}</div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {simSavedKwh.toFixed(2)} kWh · {simSavedCo2.toFixed(2)} kg CO₂
                  </div>
                </div>
              </div>
              <p className="muted" style={{ fontSize: 12, marginBottom: 0 }}>
                Virtual preview only — real devices only switch off when an admin clicks Approve on Recommendations.
              </p>
            </>
          )}
        </div>

        <div className="card">
          <h3>
            <span>Floor policy what-if</span>
            <span className="badge b-grey">Server /whatif</span>
          </h3>
          <div className="inline" style={{ marginBottom: 12 }}>
            <span>Switch off</span>
            <select value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="labs">labs</option>
              <option value="classrooms">classrooms</option>
              <option value="all">all rooms</option>
            </select>
            <span>at</span>
            <select value={offHour} onChange={(e) => setOffHour(Number(e.target.value))}>
              {[14, 15, 16, 17, 18, 19, 20].map((h) => <option key={h} value={h}>{h}:00</option>)}
            </select>
            <button className="btn go" disabled={policyBusy} onClick={runPolicy}>
              {policyBusy ? 'Running…' : 'Simulate floor'}
            </button>
          </div>
          {policyErr && <p className="err">{policyErr}</p>}
          {!policyRes ? (
            <p className="muted" style={{ fontSize: 14 }}>
              Click <b>Simulate floor</b> to highlight affected rooms on the map and compare daily baseline vs. policy energy use.
            </p>
          ) : (
            <div className="compare-grid">
              <div className="compare-box">
                <div className="muted" style={{ fontSize: 12 }}>BASELINE / DAY</div>
                <div className="stat" style={{ fontSize: 22 }}>{policyRes.baseline.kwh} <small>kWh</small></div>
                <div className="muted" style={{ fontSize: 13 }}>₹ {policyRes.baseline.rupees} · {policyRes.baseline.co2} kg CO₂</div>
              </div>
              <div className="compare-box after">
                <div className="muted" style={{ fontSize: 12 }}>AFTER POLICY ({offHour}:00)</div>
                <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>
                  {(policyRes.baseline.kwh - policyRes.new.kwh).toFixed(1)} <small>kWh saved</small>
                </div>
                <div className="muted" style={{ fontSize: 13 }}>
                  ₹ {(policyRes.baseline.rupees - policyRes.new.rupees).toFixed(0)} · {(policyRes.baseline.co2 - policyRes.new.co2).toFixed(1)} kg CO₂ saved
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
