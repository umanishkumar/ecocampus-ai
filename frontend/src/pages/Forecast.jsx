import { useState } from 'react'
import { COLORS, post, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'
import Chart from '../Plot.jsx'

export default function Forecast() {
  const { data: f, error, reload: reloadForecast } = usePoll('/forecast', 1500)
  const { data: rp, error: rpErr, reload } = usePoll('/replay', 1500)
  const [ctlErr, setCtlErr] = useState(null)
  const ctl = async (body) => {
    try {
      await post('/replay/control', body)
      setCtlErr(null)
      reload()
    } catch (e) {
      setCtlErr(e.message)
    }
  }

  if (error || rpErr) {
    return (
      <ErrorBanner
        title="Failed to load forecast"
        message={error || rpErr}
        onRetry={() => { reloadForecast(); reload() }}
      />
    )
  }

  return (
    <>
      <h2>Forecast vs actual <span className="badge b-replay">Replay (Simulated)</span></h2>
      {ctlErr && <ErrorBanner title="Replay control failed" message={ctlErr} />}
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
      {!f ? (
        <Loading text="Loading forecast chart…" />
      ) : f.timestamps.length === 0 ? (
        <EmptyState title="No forecast history yet" hint="Check backend/data/replay_sample.csv." />
      ) : (
        <div className="card">
          <Chart
            data={[
              { x: f.timestamps, y: f.actual, name: 'Actual', type: 'scatter', mode: 'lines',
                line: { color: COLORS.baseline, width: 2 } },
              { x: f.timestamps, y: f.forecast, name: 'Forecast', type: 'scatter', mode: 'lines',
                line: { color: COLORS.scenario, width: 2, dash: 'dash' } },
            ]}
            layout={{ yaxis: { title: 'Energy (kWh per hour)' } }}
          />
        </div>
      )}
      {f && f.next_hours?.length > 0 && (
        <p className="muted">
          Next 6 hours expected: {f.next_hours.map((v) => `${v} kWh`).join(' · ')}
        </p>
      )}
    </>
  )
}
