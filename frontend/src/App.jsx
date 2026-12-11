import { useState } from 'react'
import { post, usePoll } from './api.js'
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
  Overview,
  'Digital twin': DigitalTwin,
  Forecast,
  Alerts,
  Recommendations,
  'What-if': WhatIf,
  Savings,
  Network,
  Chat,
  'Audit log': Audit,
}

export default function App() {
  const [page, setPage] = useState('Overview')
  const { data: status, error, reload } = usePoll('/status', 3000)
  const { data: savings } = usePoll('/savings', 4000)
  const Page = PAGES[page]

  const toggleDry = async () => {
    try {
      await post('/settings', { dry_run: !status.dry_run })
      reload()
    } catch (e) {
      window.alert(e.message)
    }
  }

  return (
    <>
      <header>
        <div className="brand">
          <div className="brand-dot" aria-hidden="true">⚡</div>
          <div>
            <h1>Smart Campus · Team D-Block</h1>
            <div className="brand-sub">Sustainable Energy &amp; Automation Console</div>
          </div>
        </div>
        <div className="inline">
          {savings && (
            <span className="badge b-live">₹ {savings.rupees.toFixed(2)} saved so far</span>
          )}
          {error && <span className="badge b-off">Server unreachable</span>}
          {status && (
            <>
              <span className={`badge ${status.source === 'live' ? 'b-live' : 'b-replay'}`}>
                {status.source_label}
              </span>
              <span className={`badge ${status.pt_online ? 'b-on' : 'b-off'}`}>
                Packet Tracer {status.pt_online ? 'online' : 'offline'}
              </span>
              <label className="muted" style={{ fontSize: 13 }}>
                <input type="checkbox" checked={status.dry_run} onChange={toggleDry} /> Dry run
              </label>
            </>
          )}
        </div>
      </header>
      <nav>
        {Object.keys(PAGES).map((p) => (
          <button key={p} className={p === page ? 'on' : ''} onClick={() => setPage(p)}>
            {p}
          </button>
        ))}
      </nav>
      <main>
        <Page />
      </main>
    </>
  )
}
