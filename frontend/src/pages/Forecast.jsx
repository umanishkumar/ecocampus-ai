import { COLORS, post, usePoll } from '../api.js'
import Chart from '../Plot.jsx'

export default function Forecast() {
  const { data: f, error } = usePoll('/forecast', 1500)
  const { data: rp, reload } = usePoll('/replay', 1500)
  const ctl = async (body) => { await post('/replay/control', body); reload() }

  if (error) return <p className="err">{error}</p>

  return (
    <>
      <h2>Forecast vs actual <span className="badge b-replay">Replay (Simulated)</span></h2>
      {rp && (
        <div className="card inline" style={{ marginBottom: 14 }}>
          <button className="btn go" onClick={() => ctl({ action: rp.playing ? 'pause' : 'play' })}>
            {rp.playing ? '⏸ Pause' : '▶ Play'}
          </button>
          <button className="btn no" onClick={() => ctl({ action: 'reset' })}>↺ Reset</button>
          <span className="muted">Speed</span>
          {[1, 2, 5, 10].map((s) => (
            <button key={s} className={`btn ${rp.speed === s ? 'go' : 'no'}`} onClick={() => ctl({ speed: s })}>
              {s}x
            </button>
          ))}
          <span className="muted">step {rp.step} / {rp.total}</span>
        </div>
      )}
      <div className="card">
        {f ? (
          <Chart
            data={[
              { x: f.timestamps, y: f.actual, name: 'Actual', type: 'scatter', mode: 'lines',
                line: { color: COLORS.baseline, width: 2 } },
              { x: f.timestamps, y: f.forecast, name: 'Forecast', type: 'scatter', mode: 'lines',
                line: { color: COLORS.scenario, width: 2, dash: 'dash' } },
            ]}
            layout={{ yaxis: { title: 'Energy (kWh per hour)' } }}
          />
        ) : <p className="muted">Loading…</p>}
      </div>
      {f && (
        <p className="muted">
          Next 6 hours expected: {f.next_hours.map((v) => `${v} kWh`).join(' · ')}
        </p>
      )}
    </>
  )
}
