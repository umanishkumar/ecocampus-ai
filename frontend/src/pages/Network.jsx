import { useState } from 'react'
import { usePoll } from '../api.js'
import { EmptyState, PageHead } from '../Feedback.jsx'

// Person 1: drop your screenshots into frontend/public/network/ with these names
// (or edit this list). Images that don't exist yet are simply hidden.
const SHOTS = [
  { file: 'topology.png', caption: 'Packet Tracer topology: sensors, boards and the server' },
  { file: 'sensors.png', caption: 'Sensor and actuator configuration' },
  { file: 'command-proof.png', caption: 'A device switching off after Approve' },
]

function Shot({ file, caption, onFail }) {
  const [ok, setOk] = useState(true)
  if (!ok) return null
  return (
    <figure style={{ margin: 0 }}>
      <img
        className="shot"
        src={`/network/${file}`}
        alt={caption}
        onError={() => { setOk(false); onFail(file) }}
      />
      <figcaption className="muted">{caption}</figcaption>
    </figure>
  )
}

const STEPS = [
  ['Room board reports', 'Motion, temperature and light, fan and AC states, every few seconds.'],
  ['Server checks', 'Stores the reading and compares it with the timetable and weather.'],
  ['Admin approves', 'The server re-checks motion before any command is released.'],
  ['Board switches off', 'The next reading confirms it and the saving is recorded.'],
]

export default function Network() {
  const { data: status } = usePoll('/status', 3000)
  const [failed, setFailed] = useState({})
  const markFail = (file) => setFailed((f) => ({ ...f, [file]: true }))
  const noneLoaded = Object.keys(failed).length >= SHOTS.length

  return (
    <>
      <PageHead label="Cisco Packet Tracer" title="Network"
        badge={status && <span className={`badge ${status.pt_online ? 'b-on' : 'b-off'}`}>{status.pt_online ? 'Online' : 'Offline'}</span>}>
        {status && <span className="badge b-grey">Delivery: {status.mode}</span>}
      </PageHead>
      <ol className="flow section">
        {STEPS.map(([title, body], i) => (
          <li className="card" key={title}>
            <span className="flow-num">{i + 1}</span>
            <strong>{title}</strong>
            <p className="muted">{body}</p>
          </li>
        ))}
      </ol>
      <p className="muted">Only counts and device states travel over the network: no names, cameras or personal data.</p>
      {noneLoaded ? (
        <EmptyState title="No Packet Tracer screenshots yet"
          hint="Add topology.png, sensors.png and command-proof.png to frontend/public/network/, then rebuild." />
      ) : (
        <div className="split-grid">{SHOTS.map((s) => <Shot key={s.file} {...s} onFail={markFail} />)}</div>
      )}
    </>
  )
}