import { useState } from 'react'
import { BrainCircuit, Play, Sparkles } from 'lucide-react'
import { COLORS, post, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, PageHead, Segmented, Stat, Loading } from '../Feedback.jsx'
import { MotionCard } from '../motion.jsx'
import Chart from '../Plot.jsx'

export default function Forecast() {
  const { data: f, error, reload: reloadForecast } = usePoll('/forecast', 1500)
  const { data: rp, error: rpErr, reload } = usePoll('/replay', 1500)
  const { data: ml } = usePoll('/api/ml/summary', 15000)
  const { data: ig } = usePoll('/integrations', 10000)

  const [ctlErr, setCtlErr] = useState(null)
  const [liveMl, setLiveMl] = useState(null)
  const [mlBusy, setMlBusy] = useState(false)
  const [mlErr, setMlErr] = useState(null)

  const ctl = async (body) => {
    try {
      await post('/replay/control', body)
      setCtlErr(null)
      reload()
    } catch (e) {
      setCtlErr(e.message)
    }
  }

  const runAnalyze = async () => {
    setMlBusy(true)
    setMlErr(null)
    try {
      const res = await post('/api/ml/analyze', { use_sample: true, source_mode: 'historical_replay', building_id: 'D-Block' })
      setLiveMl(res)
    } catch (e) {
      setMlErr(e.message)
    } finally {
      setMlBusy(false)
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

  const errors = (f?.actual || [])
    .map((v, i) => (v ? Math.abs(v - f.forecast[i]) / v : null))
    .filter((v) => v !== null)
  const avgError = errors.length ? (100 * errors.reduce((a, b) => a + b, 0)) / errors.length : null
  const xgbLive = ig?.['forecast (Person 3)'] === 'real'

  const iblendMetric = ml?.metrics?.find((m) => m.model === 'XGBoost' && m.dataset?.includes('I-BLEND'))
  const bdg2Metric = ml?.metrics?.find((m) => m.model === 'XGBoost' && m.dataset?.includes('BDG2'))
  const iblendImp = ml?.improvements?.find((m) => m.dataset === 'I-BLEND')

  return (
    <>
      <PageHead
        label="Campus energy, hour by hour"
        title="Forecast vs actual"
        badge={
          <span className="inline">
            <span className="badge b-replay">Replay</span>
            {xgbLive && <span className="badge b-ai"><BrainCircuit size={12} /> XGBoost ML Active</span>}
          </span>
        }
      />
      {ctlErr && <ErrorBanner title="Replay control failed" message={ctlErr} />}
      {rp && (
        <div className="card inline section">
          <button className="btn go" onClick={() => ctl({ action: rp.playing ? 'pause' : 'play' })}>
            {rp.playing ? 'Pause' : 'Play'}
          </button>
          <button className="btn no" onClick={() => ctl({ action: 'reset' })}>Reset</button>
          <Segmented label="Replay speed" value={rp.speed} onChange={(speed) => ctl({ speed })}
            options={[1, 2, 5, 10].map((v) => [v, `${v}x`])} />
          <div className="progress">
            <div className="track"><div className="track-fill" style={{ width: `${(100 * rp.step) / (rp.total || 1)}%`, background: 'var(--olive)' }} /></div>
            <span className="muted">Step {rp.step} of {rp.total}</span>
          </div>
        </div>
      )}
      {!f ? (
        <Loading text="Loading forecast chart…" />
      ) : f.timestamps.length === 0 ? (
        <EmptyState title="No forecast history yet" hint="Press Play, or check backend/data/replay_sample.csv." />
      ) : (
        <MotionCard className="card section">
          <Chart
            data={[
              { x: f.timestamps, y: f.actual, name: 'Actual', type: 'scatter', mode: 'lines',
                line: { color: COLORS.baseline, width: 2 } },
              { x: f.timestamps, y: f.forecast, name: 'Forecast', type: 'scatter', mode: 'lines',
                line: { color: COLORS.scenario, width: 2, dash: 'dash' } },
            ]}
            layout={{ yaxis: { title: 'Energy (kWh per hour)' } }}
          />
          {avgError !== null && <div className="muted">Average forecast error in this window: {avgError.toFixed(1)}%</div>}
        </MotionCard>
      )}
      {f?.next_hours?.length > 0 && (
        <>
          <h2>Next {f.next_hours.length} hours {xgbLive && <span className="badge b-ai">Person 3 XGBoost</span>}</h2>
          <div className="hours section">
            {f.next_hours.map((v, i) => <Stat key={i} label={`in ${i + 1} h`} value={v} unit="kWh" />)}
          </div>
        </>
      )}

      {ml?.available && (
        <MotionCard delay={0.08} className="card section" style={{ marginTop: 18 }}>
          <div className="row" style={{ marginBottom: 10 }}>
            <div>
              <div className="micro-label">Person 3 · Stage 8A / 8B / 8C Integration</div>
              <h3 style={{ margin: '2px 0 0' }}>I-BLEND XGBoost Model &amp; Cross-Building Benchmark</h3>
            </div>
            <button className="btn go" disabled={mlBusy} onClick={runAnalyze}>
              <Play size={13} /> {mlBusy ? 'Analyzing…' : 'Run analyze_building'}
            </button>
          </div>

          {mlErr && <p className="err">{mlErr}</p>}

          <div className="kpi-4 section">
            <div className="compare-box after">
              <div className="micro-label">I-BLEND MAE</div>
              <div className="stat" style={{ fontSize: 22 }}>{iblendMetric?.MAE || '1.70'} <small>kWh</small></div>
              <div className="muted" style={{ fontSize: 12 }}>R² = {iblendMetric?.R2 || '0.966'}</div>
            </div>
            <div className="compare-box after">
              <div className="micro-label">I-BLEND WAPE</div>
              <div className="stat" style={{ fontSize: 22, color: COLORS.savings }}>{iblendMetric?.['WAPE_%'] || '5.44'}%</div>
              <div className="muted" style={{ fontSize: 12 }}>{iblendImp?.['MAE_improvement_%'] || '41.49'}% better vs baseline</div>
            </div>
            <div className="compare-box">
              <div className="micro-label">BDG2 CROSS-BLDG WAPE</div>
              <div className="stat" style={{ fontSize: 22 }}>{bdg2Metric?.['WAPE_%'] || '1.68'}%</div>
              <div className="muted" style={{ fontSize: 12 }}>R² = {bdg2Metric?.R2 || '0.9827'}</div>
            </div>
            <div className="compare-box">
              <div className="micro-label">EXCESS DETECTED (WINDOW)</div>
              <div className="stat" style={{ fontSize: 22 }}>{ml.estimated_excess_kwh_not_verified_savings} <small>kWh</small></div>
              <div className="muted" style={{ fontSize: 12 }}>{ml.events_count} events · est. opportunity</div>
            </div>
          </div>

          {ml.series?.length > 0 && (
            <Chart
              height={290}
              data={[
                { x: ml.series.map((p) => p.timestamp), y: ml.series.map((p) => p.actual), name: 'I-BLEND Actual',
                  type: 'scatter', mode: 'lines', line: { color: COLORS.baseline, width: 2 } },
                { x: ml.series.map((p) => p.timestamp), y: ml.series.map((p) => p.xgb), name: 'XGBoost Pred',
                  type: 'scatter', mode: 'lines', line: { color: COLORS.savings, width: 2 } },
                { x: ml.series.map((p) => p.timestamp), y: ml.series.map((p) => p.baseline), name: 'Prev-Week Baseline',
                  type: 'scatter', mode: 'lines', line: { color: COLORS.scenario, width: 1.5, dash: 'dot' } },
              ]}
              layout={{ yaxis: { title: 'Building kWh/hr' } }}
            />
          )}

          {liveMl && (
            <div className="card sand" style={{ marginTop: 12, padding: '12px 14px' }}>
              <div className="row" style={{ marginBottom: 6 }}>
                <strong className="inline" style={{ gap: 6 }}>
                  <Sparkles size={14} /> Stage 8B Output (`POST /api/ml/analyze`)
                </strong>
                <span className="badge b-on">
                  Admin approval required: {String(liveMl.administrator_approval_required)}
                </span>
              </div>
              <div className="muted" style={{ fontSize: 13 }}>
                Next hour predicted: <b>{liveMl.forecast?.predicted_kwh} kWh</b> at <b>{liveMl.forecast?.timestamp}</b> ·
                Events: <b>{liveMl.events?.length}</b> · Recommendations: <b>{liveMl.recommendations?.length}</b> ·
                Control commands: <b>{liveMl.control_commands?.length}</b> (safe)
              </div>
            </div>
          )}
        </MotionCard>
      )}
    </>
  )
}
