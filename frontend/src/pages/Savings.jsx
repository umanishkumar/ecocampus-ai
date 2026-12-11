import { BASE, COLORS, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'
import Chart from '../Plot.jsx'

export default function Savings() {
  const { data: s, error, reload } = usePoll('/savings', 2000)
  const { data: esg } = usePoll('/report/esg', 4000)
  if (error) return <ErrorBanner title="Failed to load savings" message={error} onRetry={reload} />
  if (!s) return <Loading text="Loading savings…" />

  const b = s.baseline_vs_actual
  const ba = s.before_after

  return (
    <>
      <div className="inline" style={{ justifyContent: 'space-between', marginBottom: 10 }}>
        <h2 style={{ margin: 0 }}>Savings &amp; ESG sustainability report</h2>
        <div className="inline no-print">
          <a className="btn outline" href={`${BASE}/report/esg.csv`} download="smart-campus-esg-report.csv">
            ⬇ Download ESG CSV
          </a>
          <button className="btn go" onClick={() => window.print()}>
            🖨 Print / Save PDF
          </button>
        </div>
      </div>

      {ba && (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3>
            <span>Before vs. After (Campus Impact)</span>
            <span className="badge b-replay">Replay (Simulated)</span>
          </h3>
          <div className="compare-grid">
            <div className="compare-box">
              <div className="muted" style={{ fontSize: 12 }}>BEFORE (BASELINE)</div>
              <div className="stat" style={{ fontSize: 22 }}>{ba.before.kwh} <small>kWh</small></div>
              <div className="muted" style={{ fontSize: 13 }}>
                ₹ {ba.before.rupees.toFixed(0)} · {ba.before.co2.toFixed(1)} kg CO₂
              </div>
            </div>
            <div className="compare-box after">
              <div className="muted" style={{ fontSize: 12 }}>AFTER (SMART CAMPUS)</div>
              <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>{ba.after.kwh} <small>kWh</small></div>
              <div className="muted" style={{ fontSize: 13 }}>
                ₹ {ba.after.rupees.toFixed(0)} · {ba.after.co2.toFixed(1)} kg CO₂
              </div>
            </div>
            <div className="compare-box after">
              <div className="muted" style={{ fontSize: 12 }}>REDUCTION</div>
              <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>{ba.reduction_pct}% <small>less energy</small></div>
              <div className="muted" style={{ fontSize: 13 }}>
                Saved {ba.saved_kwh} kWh · ₹ {ba.saved_rupees.toFixed(0)} · {ba.saved_co2.toFixed(1)} kg CO₂
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="grid" style={{ marginBottom: 14 }}>
        <div className="card"><div className="stat" style={{ color: COLORS.savings }}>₹ {s.rupees.toFixed(2)}</div><span className="muted">live confirmed saved</span></div>
        <div className="card"><div className="stat" style={{ color: COLORS.savings }}>{s.kwh.toFixed(2)} <small>kWh</small></div><span className="muted">live energy saved</span></div>
        <div className="card"><div className="stat" style={{ color: COLORS.savings }}>{s.co2.toFixed(2)} <small>kg CO₂</small></div><span className="muted">emissions avoided</span></div>
        <div className="card"><div className="stat">{s.confirmed_actions}</div><span className="muted">confirmed actions ({s.pending_actions} waiting)</span></div>
      </div>

      {esg && (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3>
            <span>ESG Sustainability Summary</span>
            <span className="badge b-live">Export-ready</span>
          </h3>
          <div className="compare-grid" style={{ marginBottom: 10 }}>
            <div className="compare-box after">
              <div className="muted" style={{ fontSize: 12 }}>TREE EQUIVALENT (LIVE)</div>
              <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>
                {esg.confirmed.trees_equivalent_per_year} <small>trees / yr</small>
              </div>
              <div className="muted" style={{ fontSize: 12 }}>Est. at 21 kg CO₂ absorbed per tree/yr</div>
            </div>
            <div className="compare-box after">
              <div className="muted" style={{ fontSize: 12 }}>TREE EQUIVALENT (REPLAY)</div>
              <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>
                {esg.before_after.trees_equivalent_per_year} <small>trees / yr</small>
              </div>
              <div className="muted" style={{ fontSize: 12 }}>From {esg.before_after.saved_co2} kg CO₂ avoided</div>
            </div>
            <div className="compare-box">
              <div className="muted" style={{ fontSize: 12 }}>COMMAND AUDIT TRAIL</div>
              <div className="inline" style={{ marginTop: 6 }}>
                {Object.keys(esg.audit_summary).length === 0 ? (
                  <span className="muted" style={{ fontSize: 13 }}>No commands logged yet</span>
                ) : (
                  Object.entries(esg.audit_summary).map(([k, v]) => (
                    <span key={k} className={`badge ${k === 'sent' ? 'b-on' : k === 'refused' || k === 'failed' ? 'b-off' : 'b-grey'}`}>
                      {k}: {v}
                    </span>
                  ))
                )}
              </div>
            </div>
          </div>
          <div className="muted" style={{ fontSize: 12 }}>
            Generated: {new Date(esg.generated_at).toLocaleString()} · Source: {esg.source}
          </div>
        </div>
      )}

      <div className="split-grid">
        <div className="card">
          <h3><span>Before vs. After energy</span> <span className="badge b-replay">Replay</span></h3>
          <Chart
            height={300}
            data={[{
              type: 'bar', x: ['Before (Baseline)', 'After (Actual)'], y: [b.baseline_kwh, b.actual_kwh],
              marker: { color: [COLORS.baseline, COLORS.savings] },
              text: [`${b.baseline_kwh} kWh`, `${b.actual_kwh} kWh`], textposition: 'auto',
            }]}
            layout={{ yaxis: { title: 'Energy (kWh)' }, showlegend: false }}
          />
        </div>
        <div className="card">
          <h3><span>Running total saved</span> <span className="badge b-live">Live</span></h3>
          {s.cumulative.length === 0 ? (
            <EmptyState
              title="No confirmed live savings yet"
              hint="Approve a recommendation; once the next sensor reading confirms the device is OFF, the saving appears here."
            />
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
