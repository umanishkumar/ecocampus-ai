import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Fan, Lightbulb, ShieldCheck, Snowflake, Sparkles, Sun, Zap } from 'lucide-react'
import { COLORS, post, usePoll } from '../api.js'
import { ErrorBanner, Loading } from '../Feedback.jsx'
import { MotionCard, useAnimatedNumber } from '../motion.jsx'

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

  const animDeltaKw = useAnimatedNumber(deltaKw, 400)
  const animSavedRs = useAnimatedNumber(simSavedRs, 450)
  const totalKw = (rooms || []).reduce((s, r) => s + (r.kw_now || 0), 0)
  const animTotalKw = useAnimatedNumber(totalKw, 500)

  if (error) return <ErrorBanner title="Failed to load digital twin" message={error} onRetry={reload} />
  if (!rooms) return <Loading text="Loading campus floor twin…" />

  const byId = Object.fromEntries(rooms.map((r) => [r.room_id, r]))
  const alertRooms = new Set((alerts || []).map((a) => a.room_id))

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
      <motion.button
        key={rid}
        type="button"
        whileHover={{ y: -2 }}
        whileTap={{ scale: 0.99 }}
        transition={{ duration: 0.14 }}
        onClick={() => setSelectedId(rid)}
        className={`twin-room ${st.cls}${isSelected ? ' selected' : ''}${isTargeted ? ' targeted' : ''}`}
      >
        <div className="row" style={{ marginBottom: 4 }}>
          <strong>{r.name}</strong>
          <span className={`badge ${st.badge}`}>
            <span className={`dot ${alertRooms.has(rid) ? 'pulse' : ''}`} />
            {st.label}
          </span>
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
            <div className="inline" style={{ marginTop: 8, gap: 5 }}>
              <span className={`twin-dev inline ${r.light_on ? 'on' : ''}`} style={{ gap: 4 }}>
                <Lightbulb size={11} /> {r.light_on ? 'ON' : 'off'}
              </span>
              <span className={`twin-dev inline ${r.fan_on ? 'on' : ''}`} style={{ gap: 4 }}>
                <Fan size={11} className={r.fan_on ? 'fan-spin-ui' : ''} /> {r.fan_on ? 'ON' : 'off'}
              </span>
              <span className={`twin-dev inline ${r.ac_on ? 'on' : ''}`} style={{ gap: 4 }}>
                <Snowflake size={11} /> {r.ac_on ? 'ON' : 'off'}
              </span>
            </div>
          </>
        ) : (
          <div className="muted" style={{ fontSize: 12, textAlign: 'left' }}>Waiting for reading…</div>
        )}
      </motion.button>
    )
  }

  return (
    <>
      <div className="page-head">
        <div>
          <div className="micro-label">Interactive Spatial Twin · D-Block</div>
          <h2>
            <span>Digital twin</span>
            <span className="badge b-live"><Zap size={12} /> {animTotalKw.toFixed(2)} kW live</span>
          </h2>
        </div>
        <div className="inline" style={{ fontSize: 12 }}>
          <span className="badge b-on"><span className="dot" /> Occupied</span>
          <span className="badge b-off"><span className="dot" /> Wastage alert</span>
          <span className="badge b-grey">Empty / No data</span>
        </div>
      </div>

      <MotionCard className="card twin-floor" style={{ marginBottom: 14 }}>
        <div className="micro-label" style={{ marginBottom: 4 }}>North Wing · Laboratories</div>
        <div className="twin-wing twin-north">{NORTH_IDS.map(renderTile)}</div>

        <div className="twin-corridor">
          <span className="inline" style={{ gap: 6 }}>
            <Zap size={13} style={{ color: 'var(--olive)' }} />
            D-BLOCK MAIN CORRIDOR BUS
          </span>
          <span className="muted inline" style={{ gap: 6 }}>
            {Number.isFinite(insights?.weather?.outside_c) && (
              <><Sun size={13} /> Outside {insights.weather.outside_c.toFixed(1)} °C ·</>
            )}
            Click any room to simulate device shutoff
          </span>
        </div>

        <div className="micro-label" style={{ marginBottom: 4 }}>South Wing · Classrooms &amp; Library</div>
        <div className="twin-wing twin-south">{SOUTH_IDS.map(renderTile)}</div>
      </MotionCard>

      <div className="split-grid">
        <MotionCard delay={0.05}>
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
                  <div className="micro-label">POWER REDUCTION</div>
                  <div className="stat" style={{ fontSize: 22 }}>{animDeltaKw.toFixed(2)} <small>kW</small></div>
                </div>
                <div className="compare-box after">
                  <div className="micro-label">PROJECTED SAVING ({simHours}h)</div>
                  <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>₹ {animSavedRs.toFixed(1)}</div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {simSavedKwh.toFixed(2)} kWh · {simSavedCo2.toFixed(2)} kg CO₂
                  </div>
                </div>
              </div>
              <div className="ai-note" style={{ marginTop: 12 }}>
                <ShieldCheck size={14} style={{ flexShrink: 0, marginTop: 1 }} />
                <span>Virtual preview only — real devices switch off only when an admin clicks Approve on Approvals.</span>
              </div>
            </>
          )}
        </MotionCard>

        <MotionCard delay={0.1}>
          <h3>
            <span>Floor policy what-if</span>
            <span className="badge b-ai"><Sparkles size={11} /> Server /whatif</span>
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
              Click <b>Simulate floor</b> to highlight affected rooms on the floor map and compare daily baseline vs. policy energy use.
            </p>
          ) : (
            <div className="compare-grid">
              <div className="compare-box">
                <div className="micro-label">BASELINE / DAY</div>
                <div className="stat" style={{ fontSize: 22 }}>{policyRes.baseline.kwh} <small>kWh</small></div>
                <div className="muted" style={{ fontSize: 13 }}>₹ {policyRes.baseline.rupees} · {policyRes.baseline.co2} kg CO₂</div>
              </div>
              <div className="compare-box after">
                <div className="micro-label">AFTER POLICY ({offHour}:00)</div>
                <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>
                  {(policyRes.baseline.kwh - policyRes.new.kwh).toFixed(1)} <small>kWh saved</small>
                </div>
                <div className="muted" style={{ fontSize: 13 }}>
                  ₹ {(policyRes.baseline.rupees - policyRes.new.rupees).toFixed(0)} · {(policyRes.baseline.co2 - policyRes.new.co2).toFixed(1)} kg CO₂ saved
                </div>
              </div>
            </div>
          )}
        </MotionCard>
      </div>
    </>
  )
}
