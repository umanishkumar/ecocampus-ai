import { useState } from 'react'
import { EmptyState } from '../Feedback.jsx'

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

export default function Network() {
  const [failed, setFailed] = useState({})
  const markFail = (file) => setFailed((f) => (f[file] ? f : { ...f, [file]: true }))
  const noneLoaded = Object.keys(failed).length >= SHOTS.length

  return (
    <>
      <h2>Network (Cisco Packet Tracer)</h2>
      <div className="card" style={{ marginBottom: 14 }}>
        <p style={{ marginTop: 0 }}>
          Each room has a microcontroller board with a motion sensor, a temperature sensor and
          switches for the light, fan and AC. A board sends one reading to the server every few
          seconds. The server stores it, checks for wastage and shows it here. When an admin clicks
          <b> Approve</b>, the server re-checks motion and sends an on/off command back; the next reading confirms it.
        </p>
        <p className="muted" style={{ marginBottom: 0 }}>
          Only counts and device states travel over the network: no names, cameras or personal data.
        </p>
        {SHOTS.map((s) => <Shot key={s.file} {...s} onFail={markFail} />)}
      </div>
      {noneLoaded && (
        <EmptyState
          title="No Packet Tracer screenshots added yet"
          hint="Person 1 can drop topology.png, sensors.png, and command-proof.png into frontend/public/network/ when ready."
        />
      )}
    </>
  )
}
