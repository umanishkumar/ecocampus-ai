import { useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Fan,
  Lightbulb,
  ShieldCheck,
  Snowflake,
  Sparkles,
  Sun,
  Users,
  X,
  Zap,
} from 'lucide-react'
import { post, usePoll } from '../api.js'
import { EmptyState, ErrorBanner, Loading } from '../Feedback.jsx'
import { ModalShell, MotionCard, useAnimatedNumber } from '../motion.jsx'

const fmtRun = (h = 0) => {
  if (!h || h <= 0) return '0m'
  const sec = Math.round(h * 3600)
  if (sec < 60) return `${sec}s`
  if (h < 1) return `${(h * 60).toFixed(1)}m`
  return `${h.toFixed(2)}h`
}

function greetingText() {
  const hr = new Date().getHours()
  if (hr < 12) return 'Good morning'
  if (hr < 17) return 'Good afternoon'
  return 'Good evening'
}

function LiveArcGauge({ totalKw, capacityKw }) {
  const rawPct = capacityKw > 0 ? Math.min(100, (totalKw / capacityKw) * 100) : 0
  const animPct = useAnimatedNumber(rawPct, 650)
  const r = 64
  const cx = 85
  const cy = 80
  const startAngle = (160 * Math.PI) / 180
  const sweep = (220 * Math.PI) / 180
  const endAngle = startAngle + sweep

  const pt = (ang) => [cx + r * Math.cos(ang), cy + r * Math.sin(ang)]
  const [sx, sy] = pt(startAngle)
  const [ex, ey] = pt(endAngle)
  const arcD = `M ${sx} ${sy} A ${r} ${r} 0 1 1 ${ex} ${ey}`

  return (
    <svg viewBox="0 0 170 116" style={{ width: '100%', maxWidth: 210, display: 'block', margin: '0 auto' }}>
      <path
        d={arcD}
        fill="none"
        stroke="rgba(23,25,23,0.09)"
        strokeWidth="12"
        strokeLinecap="round"
      />
      <motion.path
        d={arcD}
        fill="none"
        stroke="#5c6b57"
        strokeWidth="12"
        strokeLinecap="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: Math.max(0.01, rawPct / 100) }}
        transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
      />
      <text x={cx} y={cy - 4} textAnchor="middle" fontSize="22" fontWeight="600" fill="#171917">
        {animPct.toFixed(1)}%
      </text>
      <text x={cx} y={cy + 14} textAnchor="middle" fontSize="10.5" fill="#7a7f78">
        of {capacityKw.toFixed(2)} kW capacity
      </text>
    </svg>
  )
}

function MiniSparkline({ values = [] }) {
  const pts = values.slice(-14)
  if (pts.length < 2) return null
  const min = Math.min(...pts)
  const max = Math.max(...pts)
  const span = Math.max(1, max - min)
  const w = 220
  const h = 38
  const coords = pts.map((v, i) => [
    (i / (pts.length - 1)) * w,
    h - 4 - ((v - min) / span) * (h - 10),
  ])
  const d = coords.map(([x, y], i) => `${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
  const area = `${d} L ${w} ${h} L 0 ${h} Z`

  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 38, marginTop: 8, overflow: 'visible' }}>
      <defs>
        <linearGradient id="sparkFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#5c6b57" stopOpacity="0.24" />
          <stop offset="100%" stopColor="#5c6b57" stopOpacity="0.0" />
        </linearGradient>
      </defs>
      <path d={area} fill="url(#sparkFill)" />
      <motion.path
        d={d}
        fill="none"
        stroke="#5c6b57"
        strokeWidth="2"
        strokeLinecap="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 0.9, ease: 'easeOut' }}
      />
    </svg>
  )
}

function CampusDiorama({ rooms, alertRoomIds, onSelectRoom }) {
  const [hovered, setHovered] = useState(null)
  const byId = Object.fromEntries(rooms.map((r) => [r.room_id, r]))
  const colorFor = (rid) => {
    const r = byId[rid]
    if (!r || !r.has_data) return { fill: '#e6e8e3', stroke: '#b9beb6', pin: '#7a7f78' }
    if (alertRoomIds.has(rid)) return { fill: '#fcece8', stroke: '#c9523b', pin: '#c9523b' }
    if (r.motion) return { fill: '#e9f3ec', stroke: '#3e7b58', pin: '#3e7b58' }
    return { fill: '#f5f4f0', stroke: '#9aa197', pin: '#7a7f78' }
  }

  const blocks = [
    { rid: 1, x: 64, y: 56, w: 132, h: 68, tag: 'LAB 1', cx: 130, cy: 124 },
    { rid: 2, x: 244, y: 56, w: 132, h: 68, tag: 'LAB 2', cx: 310, cy: 124 },
    { rid: 3, x: 36, y: 162, w: 112, h: 68, tag: 'CLASS 1', cx: 92, cy: 162 },
    { rid: 4, x: 168, y: 162, w: 112, h: 68, tag: 'CLASS 2', cx: 224, cy: 162 },
    { rid: 5, x: 300, y: 162, w: 112, h: 68, tag: 'LIBRARY', cx: 356, cy: 162 },
  ]

  return (
    <svg viewBox="0 0 448 264" aria-label="D-Block interactive isometric campus map">
      <defs>
        <filter id="softShadow" x="-10%" y="-10%" width="120%" height="120%">
          <feDropShadow dx="0" dy="8" stdDeviation="8" floodColor="#141c16" floodOpacity="0.11" />
        </filter>
      </defs>

      {/* Isometric Slab */}
      <polygon
        points="24,40 424,40 442,246 6,246"
        fill="#cfd6cc"
        stroke="rgba(255,255,255,0.8)"
        strokeWidth="1.5"
      />

      {/* Animated Power Bus Lines along the Central Corridor */}
      <line x1="40" y1="143" x2="408" y2="143" stroke="rgba(92,107,87,0.22)" strokeWidth="4" strokeLinecap="round" />
      <line x1="40" y1="143" x2="408" y2="143" stroke="#5c6b57" strokeWidth="2" strokeLinecap="round" className="flow-line" />
      {blocks.map((b) => {
        const active = byId[b.rid]?.has_data && (byId[b.rid]?.kw_now || 0) > 0
        return (
          <line
            key={`bus-${b.rid}`}
            x1={b.cx}
            y1={b.cy}
            x2={b.cx}
            y2={143}
            stroke={active ? '#5c6b57' : 'rgba(23,25,23,0.14)'}
            strokeWidth="2"
            className={active ? 'flow-line' : ''}
          />
        )
      })}

      {/* Corridor Pill Label */}
      <rect x="136" y="133" width="176" height="19" rx="9.5" fill="rgba(255,255,255,0.9)" />
      <text x="224" y="146" textAnchor="middle" fontSize="8.5" fontWeight="700" letterSpacing="1.2" fill="#4a4f4a">
        D-BLOCK POWER BUS
      </text>

      {blocks.map((b) => {
        const r = byId[b.rid]
        const c = colorFor(b.rid)
        const kw = r?.has_data ? `${r.kw_now.toFixed(2)} kW` : 'waiting'
        const isAlert = alertRoomIds.has(b.rid)
        const isHover = hovered === b.rid

        return (
          <g
            key={b.rid}
            className="diorama-room"
            onMouseEnter={() => setHovered(b.rid)}
            onMouseLeave={() => setHovered(null)}
            onClick={() => onSelectRoom?.('Digital twin')}
            filter="url(#softShadow)"
            transform={isHover ? 'translate(0, -3)' : undefined}
          >
            {/* 3D Extruded Bottom Edge */}
            <rect x={b.x} y={b.y + 6} width={b.w} height={b.h} rx="12" fill="rgba(23,25,23,0.14)" />
            {/* Main Room Roof */}
            <rect
              x={b.x}
              y={b.y}
              width={b.w}
              height={b.h}
              rx="12"
              fill={c.fill}
              stroke={isHover ? '#181a18' : c.stroke}
              strokeWidth={isHover ? '2.4' : '1.9'}
            />

            {/* Status Pin + Radar Pulse */}
            {isAlert && <circle cx={b.x + b.w - 13} cy={b.y + 13} r="5.5" fill="#c9523b" className="radar-ring" />}
            <circle cx={b.x + b.w - 13} cy={b.y + 13} r="4.5" fill={c.pin} />

            {/* Live Equipment Indicators */}
            {r?.has_data && (
              <g transform={`translate(${b.x + b.w - 42}, ${b.y + 49})`}>
                {/* Light glow */}
                <circle cx="0" cy="0" r="4" fill={r.light_on ? '#c7822b' : 'rgba(23,25,23,0.12)'} />
                {/* Fan spinning blades */}
                <g transform="translate(14, 0)" className={r.fan_on ? 'fan-spin' : ''}>
                  <line x1="-4" y1="0" x2="4" y2="0" stroke={r.fan_on ? '#2d6e78' : 'rgba(23,25,23,0.2)'} strokeWidth="1.6" strokeLinecap="round" />
                  <line x1="0" y1="-4" x2="0" y2="4" stroke={r.fan_on ? '#2d6e78' : 'rgba(23,25,23,0.2)'} strokeWidth="1.6" strokeLinecap="round" />
                </g>
                {/* AC active pill */}
                <rect x="23" y="-4" width="9" height="8" rx="2" fill={r.ac_on ? '#3e7b58' : 'rgba(23,25,23,0.12)'} />
              </g>
            )}

            <text x={b.x + 11} y={b.y + 20} fontSize="10" fontWeight="700" letterSpacing="0.5" fill="#4a4f4a">
              {b.tag}
            </text>
            <text x={b.x + 11} y={b.y + 40} fontSize="13.5" fontWeight="700" fill="#171917">
              {kw}
            </text>
            <text x={b.x + 11} y={b.y + 55} fontSize="9.5" fill="#7a7f78">
              {r?.has_data ? `${r.temperature.toFixed(1)}°C · ${r.motion ? 'Occ' : 'Empty'}` : 'No reading'}
            </text>

            {/* Floating Agent Finding Callout on Alert */}
            {isAlert && (
              <g transform={`translate(${b.x + 4}, ${b.y - 22})`}>
                <rect x="0" y="0" width="118" height="18" rx="9" fill="#ebf3f7" stroke="#2f6076" strokeWidth="0.8" />
                <text x="59" y="12" textAnchor="middle" fontSize="8.5" fontWeight="700" fill="#2f6076">
                  WASTAGE · EMPTY ROOM
                </text>
              </g>
            )}
          </g>
        )
      })}

      {/* Top Campus Map Tag */}
      <g>
        <rect x="132" y="10" width="184" height="22" rx="11" fill="rgba(255,255,255,0.92)" />
        <text x="224" y="24" textAnchor="middle" fontSize="9.5" fontWeight="700" letterSpacing="0.7" fill="#4a4f4a">
          D-BLOCK · LIVE DIGITAL TWIN
        </text>
      </g>
    </svg>
  )
}

export default function Overview({ onNavigate }) {
  const { data: rooms, error, reload } = usePoll('/rooms', 2000)
  const { data: insights } = usePoll('/insights', 4000)
  const { data: status } = usePoll('/status', 3000)
  const { data: alerts } = usePoll('/alerts?status=open', 2000)
  const { data: recs, reload: reloadRecs } = usePoll('/recommendations', 2000)
  const { data: savings } = usePoll('/savings', 3000)
  const { data: forecast } = usePoll('/forecast', 4000)
  const { data: integrations } = usePoll('/integrations', 10000)

  const [busyId, setBusyId] = useState(null)
  const [actMsg, setActMsg] = useState({})
  const [reviewRec, setReviewRec] = useState(null)

  const totalKw = (rooms || []).reduce((s, r) => s + (r.kw_now || 0), 0)
  const animTotalKw = useAnimatedNumber(totalKw, 550)
  const animSavedRs = useAnimatedNumber(savings?.rupees || 0, 550)

  if (error) return <ErrorBanner title="Failed to load command center" message={error} onRetry={reload} />
  if (!rooms) return <Loading text="Loading D-Block command center…" />

  const act = async (id, what) => {
    setBusyId(id)
    try {
      const body = what === 'approve'
        ? { recommendation_id: id, approved_by: 'command-center' }
        : { recommendation_id: id, rejected_by: 'command-center' }
      const r = await post(`/${what}`, body)
      setActMsg((m) => ({
        ...m,
        [id]: { ok: true, text: what === 'approve' ? `Command ${r.status}: ${r.detail}` : 'Rejected' },
      }))
      if (reviewRec?.id === id) setReviewRec(null)
    } catch (e) {
      setActMsg((m) => ({ ...m, [id]: { ok: false, text: e.message } }))
    } finally {
      setBusyId(null)
      reloadRecs()
    }
  }

  const rates = insights?.rates?.device_kw || { light: 0.06, fan: 0.075, ac: 1.5 }
  const capacityKw = rooms.length * ((rates.light || 0) + (rates.fan || 0) + (rates.ac || 0))
  const acKw = rooms.reduce((s, r) => s + (r.ac_on ? (rates.ac || 1.5) : 0), 0)
  const otherKw = Math.max(0, totalKw - acKw)
  const acPct = totalKw > 0 ? Math.round((acKw / totalKw) * 100) : 0

  const occ = insights?.occupancy || { occupied: 0, empty: 0, no_data: rooms.length, total: rooms.length }
  const wx = insights?.weather
  const eq = insights?.equipment_hours
  const classes = insights?.timetable_today || []
  const openAlerts = alerts || []
  const alertRoomIds = new Set(openAlerts.map((a) => a.room_id))
  const pendingRecs = (recs || []).filter((r) => r.status === 'pending')
  const anyLive = rooms.some((r) => r.has_data)
  const occPct = occ.total > 0 ? Math.round((occ.occupied / occ.total) * 100) : 0
  const healthPct = rooms.length > 0 ? Math.round(((rooms.length - alertRoomIds.size) / rooms.length) * 100) : 100

  const pipeOpen = openAlerts.length
  const pipePend = pendingRecs.length
  const pipeConf = savings?.confirmed_actions || 0
  const pipeWait = savings?.pending_actions || 0
  const pipeTotal = Math.max(1, pipeOpen + pipePend + pipeWait + pipeConf)

  return (
    <>
      {/* Page Header Strip */}
      <div className="page-head">
        <div>
          <div className="micro-label">{greetingText()}, Operator · Sustainable Smart Campus</div>
          <h2>
            <span>Command center</span>
            {status && (
              <span className={`badge ${status.source === 'live' ? 'b-live' : 'b-replay'}`}>
                <span className={`dot ${status.source === 'live' ? 'pulse' : ''}`} />
                {status.source_label}
              </span>
            )}
          </h2>
        </div>
        <div className="inline">
          {wx && Number.isFinite(wx.outside_c) && (
            <span className="badge b-grey">
              <Sun size={12} /> Outside · {wx.outside_c.toFixed(1)} °C
            </span>
          )}
          {savings && (
            <span className="badge b-live">
              <Zap size={12} /> ₹ {animSavedRs.toFixed(2)} confirmed saved
            </span>
          )}
        </div>
      </div>

      {!anyLive && (
        <div style={{ marginBottom: 14 }}>
          <EmptyState
            title="Waiting for live sensor stream"
            hint="Start Packet Tracer or run fake_sensor.py (run.bat demo) to see live telemetry flow into the Command Center."
          />
        </div>
      )}

      {/* Kestrel Hero Diorama Panel */}
      <motion.section
        className="hero-panel"
        aria-label="Campus live command diorama"
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="hero-glass">
          <div className="row" style={{ marginBottom: 6 }}>
            <strong style={{ fontSize: 14 }}>Operations briefing</strong>
            <button className="badge b-ai" style={{ border: 0, cursor: 'pointer' }} onClick={() => onNavigate?.('Chat')}>
              <Sparkles size={12} /> Ask bot
            </button>
          </div>
          {integrations?.['forecast (Person 3)'] === 'real' && (
            <div className="badge b-on" style={{ marginBottom: 8, fontSize: 11 }}>
              XGBoost ML Connected (Person 3)
            </div>
          )}
          <p className="muted" style={{ fontSize: 12.5, margin: '0 0 12px' }}>
            {occ.occupied} of {occ.total} zones occupied · {openAlerts.length} open alert(s) · {pendingRecs.length} pending approval(s).
          </p>

          <div className="micro-label" style={{ marginBottom: 6 }}>Needs attention</div>
          {openAlerts.length === 0 ? (
            <div className="badge b-on" style={{ marginBottom: 12 }}>
              <CheckCircle2 size={12} /> All monitored rooms efficient
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12 }}>
              {openAlerts.slice(0, 2).map((a) => (
                <div
                  key={a.id}
                  onClick={() => onNavigate?.('Alerts')}
                  style={{
                    padding: '7px 10px', borderRadius: 10, background: 'var(--danger-soft)',
                    fontSize: 12, color: 'var(--ink)', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6,
                  }}
                >
                  <span className="dot pulse" style={{ color: 'var(--danger)' }} />
                  <span>{a.message}</span>
                </div>
              ))}
            </div>
          )}

          <div className="micro-label" style={{ marginBottom: 6 }}>Campus health</div>
          <div style={{ marginBottom: 8 }}>
            <div className="row" style={{ fontSize: 12 }}>
              <span>Zone efficiency</span>
              <b>{healthPct}%</b>
            </div>
            <div className="track">
              <div className="track-fill" style={{ width: `${healthPct}%`, background: healthPct === 100 ? 'var(--savings)' : 'var(--scenario)' }} />
            </div>
          </div>
          <div>
            <div className="row" style={{ fontSize: 12 }}>
              <span>Active occupancy</span>
              <b>{occPct}%</b>
            </div>
            <div className="track">
              <div className="track-fill" style={{ width: `${occPct}%`, background: 'var(--teal)' }} />
            </div>
          </div>
        </div>

        <div className="hero-center">
          <CampusDiorama rooms={rooms} alertRoomIds={alertRoomIds} onSelectRoom={onNavigate} />
        </div>

        <div className="hero-glass">
          <div className="row" style={{ marginBottom: 2 }}>
            <strong style={{ fontSize: 14 }}>Live output &amp; load</strong>
            <button className="icon-circle" title="Open Digital twin" onClick={() => onNavigate?.('Digital twin')}>
              <ArrowUpRight size={14} />
            </button>
          </div>
          <LiveArcGauge totalKw={totalKw} capacityKw={capacityKw} />
          <div style={{ textAlign: 'center', marginBottom: 10 }}>
            <span style={{ fontSize: 18, fontWeight: 700 }}>{animTotalKw.toFixed(2)} kW</span>{' '}
            <span className="muted" style={{ fontSize: 12 }}>live draw</span>
          </div>
          <div className="compare-grid" style={{ gap: 8 }}>
            <div className="compare-box" style={{ padding: '7px 10px' }}>
              <div className="micro-label">AC LOAD</div>
              <b style={{ fontSize: 13 }}>{acKw.toFixed(2)} kW</b>
            </div>
            <div className="compare-box" style={{ padding: '7px 10px' }}>
              <div className="micro-label">FANS+LIGHTS</div>
              <b style={{ fontSize: 13 }}>{otherKw.toFixed(2)} kW</b>
            </div>
          </div>
        </div>
      </motion.section>

      {/* 4-Column KPI Grid */}
      <section className="kpi-4" style={{ marginBottom: 16 }}>
        <MotionCard delay={0.04}>
          <h3>
            <span>Live power draw</span>
            <button className="icon-circle" title="Open Digital twin" onClick={() => onNavigate?.('Digital twin')}>
              <ArrowUpRight size={14} />
            </button>
          </h3>
          <div className="stat">{animTotalKw.toFixed(2)} <small>kW</small></div>
          <MiniSparkline values={forecast?.actual || []} />
          <div className="seg-bar" style={{ margin: '10px 0 6px' }}>
            <div style={{ width: `${acPct}%`, background: 'var(--olive)' }} title={`AC ${acPct}%`} />
            <div style={{ width: `${100 - acPct}%`, background: 'var(--teal)' }} title={`Fans & Lights ${100 - acPct}%`} />
          </div>
          <div className="row muted" style={{ fontSize: 12 }}>
            <span><span className="sw" style={{ background: 'var(--olive)' }} />AC {acPct}%</span>
            <span><span className="sw" style={{ background: 'var(--teal)' }} />Other {100 - acPct}%</span>
          </div>
        </MotionCard>

        <MotionCard delay={0.08}>
          <h3>
            <span>Occupancy</span>
            <span className="badge b-grey"><Users size={12} /> {occ.occupied}/{occ.total}</span>
          </h3>
          <div className="stat">{occ.occupied} <small>occupied · {occ.empty} empty</small></div>
          <div className="inline" style={{ marginTop: 12, gap: 6 }}>
            {rooms.map((r) => (
              <span
                key={r.room_id}
                className={`badge ${!r.has_data ? 'b-grey' : r.motion ? 'b-on' : 'b-replay'}`}
                style={{ fontSize: 11 }}
              >
                {r.name.replace('Classroom ', 'C')}
              </span>
            ))}
          </div>
          <div className="ai-note">
            <ShieldCheck size={14} style={{ flexShrink: 0, marginTop: 1 }} />
            <span>Timetable guard protects active classes automatically.</span>
          </div>
        </MotionCard>

        <MotionCard delay={0.12}>
          <h3>
            <span>Equipment runtime</span>
            <button className="icon-circle" title="Open Savings" onClick={() => onNavigate?.('Savings')}>
              <ArrowUpRight size={14} />
            </button>
          </h3>
          {eq ? (
            <>
              <div className="stat">{fmtRun(eq.total.ac + eq.total.fan + eq.total.light)} <small>total on-time</small></div>
              <div className="row" style={{ marginTop: 10, fontSize: 12.5 }}>
                <span className="inline" style={{ gap: 5 }}><Snowflake size={13} /> AC: <b>{fmtRun(eq.total.ac)}</b></span>
                <span className="muted">Idle {fmtRun(eq.idle.ac)}</span>
              </div>
              <div className="row" style={{ fontSize: 12.5 }}>
                <span className="inline" style={{ gap: 5 }}><Clock size={13} /> Fan/Light: <b>{fmtRun(eq.total.fan)} / {fmtRun(eq.total.light)}</b></span>
                <span className="muted">Idle {fmtRun(eq.idle.fan + eq.idle.light)}</span>
              </div>
            </>
          ) : (
            <p className="muted">Collecting runtime…</p>
          )}
        </MotionCard>

        <MotionCard delay={0.16}>
          <h3>
            <span>Action pipeline</span>
            <button className="icon-circle" title="Open Audit log" onClick={() => onNavigate?.('Audit log')}>
              <ArrowUpRight size={14} />
            </button>
          </h3>
          <div className="stat">{pipeOpen + pipePend} <small>needing review</small></div>
          <div className="seg-bar" style={{ margin: '14px 0 8px' }}>
            <div style={{ width: `${(pipeOpen / pipeTotal) * 100}%`, background: 'var(--danger)' }} />
            <div style={{ width: `${(pipePend / pipeTotal) * 100}%`, background: 'var(--scenario)' }} />
            <div style={{ width: `${(pipeWait / pipeTotal) * 100}%`, background: 'var(--teal)' }} />
            <div style={{ width: `${(pipeConf / pipeTotal) * 100}%`, background: 'var(--savings)' }} />
          </div>
          <div className="row muted" style={{ fontSize: 12 }}>
            <span>Alerts {pipeOpen} · Pending {pipePend}</span>
            <span>Confirmed {pipeConf}</span>
          </div>
        </MotionCard>
      </section>

      {/* 2-Column Operational Action Row */}
      <section className="ops-split" style={{ marginBottom: 16 }}>
        <MotionCard delay={0.18}>
          <h3>
            <span>Pending approvals <span className="muted" style={{ fontWeight: 400, fontSize: 13 }}>({pendingRecs.length} waiting)</span></span>
            <button className="icon-circle" title="Open all Approvals" onClick={() => onNavigate?.('Approvals')}>
              <ArrowUpRight size={14} />
            </button>
          </h3>
          {pendingRecs.length === 0 ? (
            <EmptyState
              title="No pending approvals"
              hint="When empty rooms waste power outside class hours, human-in-the-loop approvals appear here."
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <AnimatePresence>
                {pendingRecs.slice(0, 2).map((r, idx) => (
                  <motion.div
                    key={r.id}
                    layout
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, scale: 0.96 }}
                    className={idx === 0 ? 'card sand' : 'compare-box'}
                    style={{ padding: '14px 16px' }}
                  >
                    <div className="row" style={{ marginBottom: 6 }}>
                      <strong>{r.room_name}: Switch {r.action} {r.device.toUpperCase()}</strong>
                      <span className="badge b-replay">{idx === 0 ? 'Awaiting approval' : 'Queued'}</span>
                    </div>
                    <div className="compare-grid" style={{ gap: 8, marginBottom: 8 }}>
                      <div><div className="micro-label">ENERGY</div><b>{r.kwh} kWh</b></div>
                      <div><div className="micro-label">SAVINGS</div><b style={{ color: 'var(--savings)' }}>₹ {r.rupees}</b></div>
                      <div><div className="micro-label">CO₂</div><b>{r.co2} kg</b></div>
                      <div><div className="micro-label">SAFETY</div><b>Motion check</b></div>
                    </div>
                    {r.tags?.length > 0 && (
                      <div className="inline" style={{ marginBottom: 8 }}>
                        {r.tags.map((t) => <span key={t} className="badge b-grey">{t}</span>)}
                      </div>
                    )}
                    <p className="muted" style={{ fontSize: 12.5, margin: '0 0 10px' }}>{r.reason}</p>
                    <div className="inline">
                      <button className="btn no" onClick={() => setReviewRec(r)}>Review</button>
                      <button className="btn ok" disabled={busyId === r.id} onClick={() => act(r.id, 'approve')}>
                        {busyId === r.id ? 'Checking…' : 'Approve and execute'}
                      </button>
                      <button className="btn no" disabled={busyId === r.id} onClick={() => act(r.id, 'reject')}>Reject</button>
                    </div>
                    {actMsg[r.id] && <div className={actMsg[r.id].ok ? 'muted' : 'err'} style={{ marginTop: 6, fontSize: 12.5 }}>{actMsg[r.id].text}</div>}
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          )}
        </MotionCard>

        <MotionCard delay={0.2}>
          <h3>
            <span>Active alerts <span className="muted" style={{ fontWeight: 400, fontSize: 13 }}>({openAlerts.length} open)</span></span>
            <button className="icon-circle" title="View all Alerts" onClick={() => onNavigate?.('Alerts')}>
              <ArrowUpRight size={14} />
            </button>
          </h3>
          {openAlerts.length === 0 ? (
            <EmptyState title="No active alerts" hint="All monitored zones are currently efficient or in class." />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <AnimatePresence>
                {openAlerts.slice(0, 6).map((a) => (
                  <motion.div
                    key={a.id}
                    layout
                    initial={{ opacity: 0, x: -6 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0, x: 6 }}
                    className="cal-row"
                    style={{ marginBottom: 0, justifyContent: 'space-between' }}
                  >
                    <div className="inline" style={{ flexWrap: 'nowrap' }}>
                      <span className="dot pulse" style={{ color: 'var(--danger)', flexShrink: 0 }} />
                      <div>
                        <div style={{ fontSize: 13.5, fontWeight: 600 }}>{a.message}</div>
                        <div className="muted" style={{ fontSize: 11.5 }}>
                          {a.type.replace(/_/g, ' ')} · {new Date(a.created_at).toLocaleTimeString()}
                        </div>
                      </div>
                    </div>
                    <span className="badge b-off">{a.device.toUpperCase()}</span>
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          )}
        </MotionCard>
      </section>

      {/* Monitored Rooms + Today's Timetable */}
      <section className="ops-split">
        <MotionCard delay={0.22}>
          <h3>
            <span>Monitored zones (5)</span>
            <button className="icon-circle" title="Open Digital twin" onClick={() => onNavigate?.('Digital twin')}>
              <ArrowUpRight size={14} />
            </button>
          </h3>
          <div className="grid">
            {rooms.map((r) => (
              <motion.div
                className="compare-box"
                key={r.room_id}
                whileHover={{ y: -2 }}
                transition={{ duration: 0.14 }}
                style={{ cursor: 'pointer' }}
                onClick={() => onNavigate?.('Digital twin')}
              >
                <div className="row" style={{ marginBottom: 4 }}>
                  <strong>{r.name}</strong>
                  <span className={`badge ${!r.has_data ? 'b-grey' : alertRoomIds.has(r.room_id) ? 'b-off' : r.motion ? 'b-on' : 'b-grey'}`}>
                    {!r.has_data ? 'No data' : alertRoomIds.has(r.room_id) ? 'Alert' : r.motion ? 'Occupied' : 'Empty'}
                  </span>
                </div>
                {r.schedule && (
                  <div className="muted" style={{ fontSize: 11.5, marginBottom: 6 }}>
                    {r.schedule.busy ? 'In class: ' : ''}{r.schedule.note}
                  </div>
                )}
                {r.has_data ? (
                  <>
                    <div className="row" style={{ fontSize: 12.5 }}>
                      <span>Temp · Load</span>
                      <b>{r.temperature.toFixed(1)} °C · {r.kw_now.toFixed(2)} kW</b>
                    </div>
                    <div className="inline" style={{ marginTop: 6, gap: 4 }}>
                      <span className={`twin-dev inline ${r.light_on ? 'on' : ''}`} style={{ gap: 3 }}>
                        <Lightbulb size={11} /> {fmtRun(r.running_hours?.light)}
                      </span>
                      <span className={`twin-dev inline ${r.fan_on ? 'on' : ''}`} style={{ gap: 3 }}>
                        <Fan size={11} className={r.fan_on ? 'fan-spin-ui' : ''} /> {fmtRun(r.running_hours?.fan)}
                      </span>
                      <span className={`twin-dev inline ${r.ac_on ? 'on' : ''}`} style={{ gap: 3 }}>
                        <Snowflake size={11} /> {fmtRun(r.running_hours?.ac)}
                      </span>
                    </div>
                  </>
                ) : (
                  <div className="muted" style={{ fontSize: 12 }}>Waiting for reading…</div>
                )}
              </motion.div>
            ))}
          </div>
        </MotionCard>

        <MotionCard delay={0.24}>
          <h3>
            <span>Today&apos;s timetable</span>
            <span className="badge b-grey">Simulated CSV</span>
          </h3>
          {classes.length === 0 ? (
            <EmptyState title="No classes scheduled today" hint="Timetable CSV has no entries for today's weekday." />
          ) : (
            classes.map((c, idx) => (
              <div className="cal-row" key={`${c.room_id}-${c.start}-${idx}`}>
                <div className={`cal-badge ${c.status === 'running' ? 'now' : ''}`}>
                  <span>{c.day}</span>
                  <strong>{c.start}</strong>
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 13.5, fontWeight: 600 }}>{c.room_name} · {c.subject}</div>
                  <div className="muted" style={{ fontSize: 12 }}>{c.start} – {c.end}</div>
                </div>
                <span className={`badge ${c.status === 'running' ? 'b-on' : c.status === 'starting_soon' ? 'b-replay' : 'b-grey'}`}>
                  {c.status.replace('_', ' ')}
                </span>
              </div>
            ))
          )}
        </MotionCard>
      </section>

      {/* Kestrel Approval Review Modal */}
      <ModalShell open={Boolean(reviewRec)} onClose={() => setReviewRec(null)} title="Review recommendation">
        {reviewRec && (
          <>
            <div className="row" style={{ marginBottom: 10 }}>
              <div>
                <div className="micro-label">APPROVAL REVIEW</div>
                <strong style={{ fontSize: 18 }}>{reviewRec.room_name}: {reviewRec.device.toUpperCase()} {reviewRec.action}</strong>
              </div>
              <button className="icon-circle" onClick={() => setReviewRec(null)} aria-label="Close review">
                <X size={14} />
              </button>
            </div>
            <div className="compare-grid" style={{ marginBottom: 12 }}>
              <div className="compare-box after">
                <div className="micro-label">PROJECTED ENERGY</div>
                <b style={{ fontSize: 18 }}>{reviewRec.kwh} kWh</b>
              </div>
              <div className="compare-box after">
                <div className="micro-label">MONEY SAVED</div>
                <b style={{ fontSize: 18, color: 'var(--savings)' }}>₹ {reviewRec.rupees}</b>
              </div>
              <div className="compare-box after">
                <div className="micro-label">CO₂ AVOIDED</div>
                <b style={{ fontSize: 18 }}>{reviewRec.co2} kg</b>
              </div>
            </div>
            <p className="muted" style={{ fontSize: 13.5 }}>{reviewRec.reason}</p>
            <div className="ai-note" style={{ marginBottom: 14 }}>
              <ShieldCheck size={15} style={{ flexShrink: 0 }} />
              <span>Server will verify reading freshness (&lt;30s) and re-check motion both on Approve and when the board collects the command.</span>
            </div>
            <div className="inline">
              <button className="btn ok" disabled={busyId === reviewRec.id} onClick={() => act(reviewRec.id, 'approve')}>
                {busyId === reviewRec.id ? 'Checking…' : 'Approve and execute'}
              </button>
              <button className="btn no" disabled={busyId === reviewRec.id} onClick={() => act(reviewRec.id, 'reject')}>
                Reject
              </button>
            </div>
          </>
        )}
      </ModalShell>
    </>
  )
}
