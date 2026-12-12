import { useState } from 'react'
import { CalendarClock, Sparkles, Thermometer } from 'lucide-react'
import { COLORS, post, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, PageHead, Segmented } from '../Feedback.jsx'
import { MotionCard } from '../motion.jsx'
import Chart from '../Plot.jsx'

export default function WhatIf() {
  const [target, setTarget] = useState('labs')
  const [hour, setHour] = useState(17)
  const [acTemp, setAcTemp] = useState(24)
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)

  const [optDay, setOptDay] = useState('Mon')
  const { data: opt, error: optErr } = usePoll(`/api/energy/optimize?day=${optDay}`, 15000)

  const run = async () => {
    setBusy(true)
    try {
      setRes(await post('/whatif', { target, off_hour: Number(hour), ac_temp_c: Number(acTemp) }))
      setErr(null)
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  const saved = res && {
    kwh: res.baseline.kwh - res.new.kwh,
    rupees: res.baseline.rupees - res.new.rupees,
    co2: res.baseline.co2 - res.new.co2,
  }

  return (
    <>
      <PageHead
        label="Try a policy change before touching real rooms"
        title="What-if scenario"
        badge={<span className="badge b-ai"><Sparkles size={12} /> Person 4 Energy</span>}
      />

      <div className="card inline section">
        <span>Switch off</span>
        <Segmented
          label="Room group"
          value={target}
          onChange={setTarget}
          options={[['labs', 'Labs'], ['classrooms', 'Classrooms'], ['library', 'Library'], ['all', 'All rooms']]}
        />
        <span>at</span>
        <select value={hour} onChange={(e) => setHour(e.target.value)} aria-label="Shutoff hour">
          {[14, 15, 16, 17, 18, 19, 20, 21].map((h) => <option key={h} value={h}>{h}:00</option>)}
        </select>
        <span className="inline" style={{ gap: 4 }}>
          <Thermometer size={14} /> AC
        </span>
        <select value={acTemp} onChange={(e) => setAcTemp(e.target.value)} aria-label="AC setpoint">
          {[22, 23, 24, 25, 26, 27].map((t) => <option key={t} value={t}>{t} °C</option>)}
        </select>
        <button className="btn go" disabled={busy} onClick={run}>
          {busy ? 'Running…' : 'Run scenario'}
        </button>
      </div>

      {err && <ErrorBanner title="Could not run scenario" message={err} onRetry={run} />}
      {!res ? (
        <EmptyState
          title="Compare a shutoff &amp; AC setpoint policy"
          hint="Choose a room group, shutoff hour, and AC setpoint above, then click Run scenario."
        />
      ) : (
        <MotionCard className="card section">
          <Chart
            height={300}
            data={[{
              type: 'bar', x: ['Baseline', 'Scenario'], y: [res.baseline.kwh, res.new.kwh],
              marker: { color: [COLORS.baseline, COLORS.scenario] },
              text: [`${res.baseline.kwh} kWh`, `${res.new.kwh} kWh`], textposition: 'auto',
            }]}
            layout={{ yaxis: { title: 'Energy per day (kWh)' }, showlegend: false }}
          />
          <div className="compare-grid">
            <div className="compare-box after">
              <div className="micro-label">DAILY ENERGY SAVED</div>
              <div className="stat" style={{ color: COLORS.savings }}>{saved.kwh.toFixed(1)} <small>kWh / day</small></div>
            </div>
            <div className="compare-box after">
              <div className="micro-label">DAILY COST SAVED</div>
              <div className="stat" style={{ color: COLORS.savings }}>₹ {saved.rupees.toFixed(0)} <small>/ day</small></div>
            </div>
            <div className="compare-box after">
              <div className="micro-label">CO₂ AVOIDED</div>
              <div className="stat" style={{ color: COLORS.savings }}>{saved.co2.toFixed(1)} <small>kg / day</small></div>
            </div>
          </div>
        </MotionCard>
      )}

      <MotionCard delay={0.08} className="card" style={{ marginTop: 18 }}>
        <div className="row" style={{ marginBottom: 10 }}>
          <div className="inline" style={{ gap: 8 }}>
            <CalendarClock size={18} />
            <div>
              <div className="micro-label">Person 4 Schedule Optimizer</div>
              <h3 style={{ margin: 0 }}>Peak Load Spreading &amp; Small-Class Merging</h3>
            </div>
          </div>
          <Segmented
            label="Day"
            value={optDay}
            onChange={setOptDay}
            options={[['Mon', 'Mon'], ['Tue', 'Tue'], ['Wed', 'Wed'], ['Thu', 'Thu'], ['Fri', 'Fri'], ['Sat', 'Sat']]}
          />
        </div>

        {optErr && <p className="err">{optErr}</p>}
        {opt && (
          <>
            <div className="compare-grid section">
              <div className="compare-box after">
                <div className="micro-label">PEAK LAB REDUCTION</div>
                <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>
                  {opt.summary.peak_reduction_kw} <small>kW ({opt.summary.peak_reduction_pct}%)</small>
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  {opt.heavy_load_spreading.before_peak_kw} kW → {opt.heavy_load_spreading.after_peak_kw} kW
                </div>
              </div>
              <div className="compare-box after">
                <div className="micro-label">CLASS MERGING SAVINGS</div>
                <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>
                  {opt.summary.kwh_saved} <small>kWh / day</small>
                </div>
                <div className="muted" style={{ fontSize: 12 }}>
                  ₹ {opt.summary.rupees_saved} · {opt.summary.co2_saved} kg CO₂
                </div>
              </div>
            </div>

            <div className="split-grid">
              <div>
                <div className="micro-label" style={{ marginBottom: 6 }}>Lab load spreading moves</div>
                {opt.heavy_load_spreading.moves.length === 0 ? (
                  <p className="muted" style={{ fontSize: 13 }}>No overlapping lab peaks on {optDay}.</p>
                ) : (
                  opt.heavy_load_spreading.moves.map((m, i) => (
                    <div key={i} className="compare-box" style={{ marginBottom: 8 }}>
                      <b>{m.room_name} · {m.subject}</b> ({m.from_slot} → {m.to_slot})
                      <div className="muted" style={{ fontSize: 12 }}>{m.reason}</div>
                    </div>
                  ))
                )}
              </div>
              <div>
                <div className="micro-label" style={{ marginBottom: 6 }}>Class consolidation suggestions</div>
                {[...opt.class_merging.merges, ...opt.class_merging.consolidations].length === 0 ? (
                  <p className="muted" style={{ fontSize: 13 }}>No mergeable classes on {optDay}.</p>
                ) : (
                  [...opt.class_merging.merges, ...opt.class_merging.consolidations].map((c, i) => (
                    <div key={i} className="compare-box" style={{ marginBottom: 8 }}>
                      <b>{c.from_room} → {c.to_room}</b> (saves {c.saved_kwh} kWh)
                      <div className="muted" style={{ fontSize: 12 }}>{c.reason}</div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </>
        )}
      </MotionCard>
    </>
  )
}
