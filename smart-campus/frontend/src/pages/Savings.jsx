import { COLORS, usePoll } from '../api.js'
import Chart from '../Plot.jsx'

export default function Savings() {
  const { data: s, error } = usePoll('/savings', 2000)
  if (error) return <p className="err">{error}</p>
  if (!s) return <p className="muted">Loading…</p>
  const b = s.baseline_vs_actual
  return (
    <>
      <h2>Savings</h2>
      <div className="grid" style={{ marginBottom: 14 }}>
        <div className="card"><div className="stat" style={{ color: COLORS.savings }}>₹ {s.rupees.toFixed(2)}</div><span className="muted">saved (confirmed)</span></div>
        <div className="card"><div className="stat" style={{ color: COLORS.savings }}>{s.kwh.toFixed(2)} <small>kWh</small></div><span className="muted">energy saved</span></div>
        <div className="card"><div className="stat" style={{ color: COLORS.savings }}>{s.co2.toFixed(2)} <small>kg CO₂</small></div><span className="muted">emissions avoided</span></div>
        <div className="card"><div className="stat">{s.confirmed_actions}</div><span className="muted">confirmed actions ({s.pending_actions} waiting for confirmation)</span></div>
      </div>
      <div className="grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))' }}>
        <div className="card">
          <h3>Baseline vs actual <span className="badge b-replay">Replay</span></h3>
          <Chart
            height={300}
            data={[{
              type: 'bar', x: ['Baseline', 'Actual'], y: [b.baseline_kwh, b.actual_kwh],
              marker: { color: [COLORS.baseline, COLORS.savings] },
              text: [`${b.baseline_kwh} kWh`, `${b.actual_kwh} kWh`], textposition: 'auto',
            }]}
            layout={{ yaxis: { title: 'Energy (kWh)' }, showlegend: false }}
          />
        </div>
        <div className="card">
          <h3>Running total saved <span className="badge b-live">Live</span></h3>
          {s.cumulative.length === 0 ? (
            <p className="muted">Approve a recommendation and the confirmed saving appears here.</p>
          ) : (
            <Chart
              height={300}
              data={[{
                type: 'scatter', mode: 'lines+markers', x: s.cumulative.map((c) => c.t),
                y: s.cumulative.map((c) => c.rupees), line: { color: COLORS.savings, shape: 'hv' },
              }]}
              layout={{ yaxis: { title: 'Saved so far (₹)' }, showlegend: false }}
            />
          )}
        </div>
      </div>
    </>
  )
}
