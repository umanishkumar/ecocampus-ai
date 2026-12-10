import { useState } from 'react'
import { COLORS, post } from '../api.js'
import Chart from '../Plot.jsx'

export default function WhatIf() {
  const [target, setTarget] = useState('labs')
  const [hour, setHour] = useState(17)
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)

  const run = async () => {
    try { setRes(await post('/whatif', { target, off_hour: Number(hour) })); setErr(null) }
    catch (e) { setErr(e.message) }
  }
  const saved = res && {
    kwh: res.baseline.kwh - res.new.kwh,
    rupees: res.baseline.rupees - res.new.rupees,
    co2: res.baseline.co2 - res.new.co2,
  }

  return (
    <>
      <h2>What-if scenario</h2>
      <div className="card inline" style={{ marginBottom: 14 }}>
        <span>Switch off</span>
        <select value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="labs">labs</option>
          <option value="classrooms">classrooms</option>
          <option value="all">all rooms</option>
        </select>
        <span>at</span>
        <select value={hour} onChange={(e) => setHour(e.target.value)}>
          {[14, 15, 16, 17, 18, 19, 20].map((h) => <option key={h} value={h}>{h}:00</option>)}
        </select>
        <button className="btn go" onClick={run}>Run scenario</button>
      </div>
      {err && <p className="err">{err}</p>}
      {res && (
        <div className="card">
          <Chart
            height={300}
            data={[{
              type: 'bar', x: ['Baseline', 'Scenario'], y: [res.baseline.kwh, res.new.kwh],
              marker: { color: [COLORS.baseline, COLORS.scenario] },
              text: [`${res.baseline.kwh} kWh`, `${res.new.kwh} kWh`], textposition: 'auto',
            }]}
            layout={{ yaxis: { title: 'Energy per day (kWh)' }, showlegend: false }}
          />
          <div className="grid">
            <div className="stat" style={{ color: COLORS.savings }}>{saved.kwh.toFixed(1)} <small>kWh saved / day</small></div>
            <div className="stat" style={{ color: COLORS.savings }}>₹ {saved.rupees.toFixed(0)} <small>saved / day</small></div>
            <div className="stat" style={{ color: COLORS.savings }}>{saved.co2.toFixed(1)} <small>kg CO₂ saved / day</small></div>
          </div>
        </div>
      )}
    </>
  )
}
