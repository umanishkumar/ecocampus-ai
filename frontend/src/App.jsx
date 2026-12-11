import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import {
  Activity,
  AlertTriangle,
  Bell,
  CheckCircle2,
  Cpu,
  Search,
  Sparkles,
  X,
} from 'lucide-react'
import { post, usePoll } from './api.js'
import { ModalShell, PageFrame } from './motion.jsx'
import Overview from './pages/Overview.jsx'
import Forecast from './pages/Forecast.jsx'
import Alerts from './pages/Alerts.jsx'
import Recommendations from './pages/Recommendations.jsx'
import WhatIf from './pages/WhatIf.jsx'
import Savings from './pages/Savings.jsx'
import Network from './pages/Network.jsx'
import Chat from './pages/Chat.jsx'
import Audit from './pages/Audit.jsx'
import DigitalTwin from './pages/DigitalTwin.jsx'

const PAGES = {
  'Command center': Overview,
  'Digital twin': DigitalTwin,
  Forecast,
  Alerts,
  Approvals: Recommendations,
  'What-if': WhatIf,
  Savings,
  Network,
  'Audit log': Audit,
}

export default function App() {
  const [page, setPage] = useState('Command center')
  const [bellOpen, setBellOpen] = useState(false)
  const [bellFilter, setBellFilter] = useState('all')
  const [searchOpen, setSearchOpen] = useState(false)
  const [searchQ, setSearchQ] = useState('')

  const { data: status, error, reload } = usePoll('/status', 3000)
  const { data: alerts } = usePoll('/alerts?status=open', 3000)
  const { data: recs } = usePoll('/recommendations', 3000)
  const { data: rooms } = usePoll('/rooms', 4000)

  const openAlerts = alerts || []
  const pendingRecs = (recs || []).filter((r) => r.status === 'pending')
  const notifCount = openAlerts.length + pendingRecs.length
  const Page = page === 'Chat' ? Chat : (PAGES[page] || Overview)

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setSearchOpen((v) => !v)
      } else if (e.key === 'Escape') {
        setBellOpen(false)
        setSearchOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const toggleDry = async () => {
    try {
      await post('/settings', { dry_run: !status.dry_run })
      reload()
    } catch (e) {
      window.alert(e.message)
    }
  }

  const go = (target) => {
    setPage(target)
    setBellOpen(false)
    setSearchOpen(false)
  }

  const q = searchQ.trim().toLowerCase()
  const filteredPages = Object.keys(PAGES).filter((p) => !q || p.toLowerCase().includes(q))
  const filteredRooms = (rooms || []).filter((r) => !q || r.name.toLowerCase().includes(q))

  return (
    <>
      <div className="topbar-wrap">
        <header className="topbar">
          <div className="brand" onClick={() => go('Command center')}>
            <div className="brand-mark" aria-hidden="true">D</div>
            <div>
              <h1 className="brand-title">Smart Campus</h1>
              <div className="brand-sub">D-Block · Command Center</div>
            </div>
          </div>

          <nav className="pill-nav" aria-label="Primary navigation">
            {Object.keys(PAGES).map((p) => {
              const count = p === 'Alerts' ? openAlerts.length : p === 'Approvals' ? pendingRecs.length : 0
              const active = p === page
              return (
                <button key={p} className={active ? 'on' : ''} onClick={() => go(p)}>
                  {active && (
                    <motion.span
                      layoutId="active-nav-pill"
                      className="nav-active-bg"
                      transition={{ type: 'spring', stiffness: 420, damping: 32 }}
                    />
                  )}
                  <span className="nav-label">{p}</span>
                  {count > 0 && (
                    <span className={`nav-cnt ${p === 'Alerts' ? 'crit' : 'warn'}`}>{count}</span>
                  )}
                </button>
              )
            })}
          </nav>

          <div className="top-actions">
            <button
              type="button"
              className="ask-pill"
              onClick={() => go('Chat')}
              style={page === 'Chat' ? { outline: '2px solid var(--ai-ink)' } : undefined}
            >
              <Sparkles size={14} />
              <span>Ask Campus Bot</span>
            </button>

            <button
              type="button"
              className="icon-circle"
              title="Quick jump (Ctrl+K)"
              aria-label="Quick search"
              onClick={() => { setSearchOpen(true); setBellOpen(false) }}
            >
              <Search size={14} />
            </button>

            <div style={{ position: 'relative' }}>
              <button
                type="button"
                className="icon-circle"
                title="Notifications"
                aria-label="Notifications"
                onClick={() => setBellOpen((v) => !v)}
              >
                <Bell size={14} />
                {notifCount > 0 && <span className="bell-dot">{notifCount}</span>}
              </button>

              <AnimatePresence>
                {bellOpen && (
                  <motion.div
                    className="popover-card"
                    initial={{ opacity: 0, y: 8, scale: 0.96 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 6, scale: 0.96 }}
                    transition={{ duration: 0.16 }}
                  >
                    <div className="row" style={{ marginBottom: 8 }}>
                      <strong style={{ fontSize: 14 }}>Notifications</strong>
                      <button className="icon-circle" onClick={() => setBellOpen(false)} aria-label="Close">
                        <X size={13} />
                      </button>
                    </div>
                    <div className="inline" style={{ marginBottom: 10 }}>
                      {[
                        ['all', `All ${notifCount}`],
                        ['alerts', `Alerts ${openAlerts.length}`],
                        ['approvals', `Needs me ${pendingRecs.length}`],
                      ].map(([k, lbl]) => (
                        <button
                          key={k}
                          className={`btn ${bellFilter === k ? 'go' : 'no'}`}
                          style={{ padding: '4px 10px', fontSize: 11.5 }}
                          onClick={() => setBellFilter(k)}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                    <div style={{ maxHeight: 240, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
                      {notifCount === 0 && (
                        <div className="muted" style={{ fontSize: 12.5, padding: '10px 4px' }}>
                          All quiet — no open alerts or pending approvals.
                        </div>
                      )}
                      {(bellFilter === 'all' || bellFilter === 'approvals') && pendingRecs.map((r) => (
                        <button key={`rec-${r.id}`} className="popover-item sand" onClick={() => go('Approvals')}>
                          <CheckCircle2 size={14} style={{ color: 'var(--scenario)', flexShrink: 0 }} />
                          <div style={{ textAlign: 'left' }}>
                            <div style={{ fontWeight: 600, fontSize: 12.5 }}>
                              Approve {r.room_name} {r.device.toUpperCase()} {r.action}
                            </div>
                            <div className="muted" style={{ fontSize: 11.5 }}>Saves ₹ {r.rupees} · {r.kwh} kWh</div>
                          </div>
                        </button>
                      ))}
                      {(bellFilter === 'all' || bellFilter === 'alerts') && openAlerts.map((a) => (
                        <button key={`al-${a.id}`} className="popover-item" onClick={() => go('Alerts')}>
                          <AlertTriangle size={14} style={{ color: 'var(--danger)', flexShrink: 0 }} />
                          <div style={{ textAlign: 'left' }}>
                            <div style={{ fontWeight: 600, fontSize: 12.5 }}>{a.message}</div>
                            <div className="muted" style={{ fontSize: 11.5 }}>{a.type.replace(/_/g, ' ')}</div>
                          </div>
                        </button>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {error && <span className="badge b-off"><span className="dot" /> Offline</span>}
            {status && (
              <>
                <span className={`badge ${status.pt_online ? 'b-on' : 'b-off'}`}>
                  <span className={`dot ${status.pt_online ? 'pulse' : ''}`} />
                  {status.pt_online ? 'PT live' : 'PT offline'}
                </span>
                <label className="dry-pill" title="Rehearsal mode: logs approvals without sending to devices">
                  <input type="checkbox" checked={status.dry_run} onChange={toggleDry} />
                  <span>Dry run</span>
                </label>
              </>
            )}
          </div>
        </header>
      </div>

      <main>
        <AnimatePresence mode="wait">
          <PageFrame pageKey={page}>
            <Page onNavigate={go} />
          </PageFrame>
        </AnimatePresence>
      </main>

      {/* Kestrel Quick Search / Command Jump Modal */}
      <ModalShell open={searchOpen} onClose={() => setSearchOpen(false)} title="Quick command">
        <div className="row" style={{ marginBottom: 10 }}>
          <strong style={{ fontSize: 15 }}>Quick jump</strong>
          <button className="icon-circle" onClick={() => setSearchOpen(false)} aria-label="Close search">
            <X size={14} />
          </button>
        </div>
        <input
          type="text"
          autoFocus
          value={searchQ}
          onChange={(e) => setSearchQ(e.target.value)}
          placeholder="Search views, rooms, or ask Campus Bot…"
          style={{ width: '100%', marginBottom: 12 }}
        />
        <div className="micro-label" style={{ marginBottom: 6 }}>Views</div>
        <div className="inline" style={{ marginBottom: 12 }}>
          {filteredPages.map((p) => (
            <button key={p} className="btn no" style={{ padding: '6px 12px', fontSize: 12.5 }} onClick={() => go(p)}>
              <Activity size={13} /> {p}
            </button>
          ))}
          <button className="ask-pill" onClick={() => go('Chat')}>
            <Sparkles size={13} /> Ask Campus Bot
          </button>
        </div>
        {filteredRooms.length > 0 && (
          <>
            <div className="micro-label" style={{ marginBottom: 6 }}>Zones (open in Digital Twin)</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {filteredRooms.map((r) => (
                <button key={r.room_id} className="popover-item" onClick={() => go('Digital twin')}>
                  <Cpu size={14} style={{ color: 'var(--olive)' }} />
                  <div style={{ flex: 1, textAlign: 'left', fontSize: 13 }}>
                    <b>{r.name}</b>{' '}
                    <span className="muted">
                      {r.has_data ? `${r.kw_now.toFixed(2)} kW · ${r.temperature.toFixed(1)}°C · ${r.motion ? 'Occupied' : 'Empty'}` : 'Waiting for data'}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </>
        )}
      </ModalShell>
    </>
  )
}
