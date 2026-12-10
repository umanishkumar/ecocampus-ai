import { useState } from 'react'

// Person 1: drop your screenshots into frontend/public/network/ with these names
// (or edit this list). Images that don't exist yet are simply hidden.
const SHOTS = [
  { file: 'topology.png', caption: 'Packet Tracer topology: sensors, boards and the server' },
  { file: 'sensors.png', caption: 'Sensor and actuator configuration' },
  { file: 'command-proof.png', caption: 'A device switching off after Approve' },
]

function Shot({ file, caption }) {
  const [ok, setOk] = useState(true)
  if (!ok) return null
  return (
    <figure style={{ margin: 0 }}>
      <img className="shot" src={`/network/${file}`} alt={caption} onError={() => setOk(false)} />
      <figcaption className="muted">{caption}</figcaption>
    </figure>
  )
}

export default function Network() {
  return (
    <>
      <h2>Network (Cisco Packet Tracer)</h2>
      <div className="card">
        <p>
          Each room has a microcontroller board with a motion sensor, a temperature sensor and
          switches for the light, fan and AC. A board sends one reading to the server every few
          seconds. The server stores it, checks for wastage and shows it here. When an admin clicks
          <b> Approve</b>, the server sends an on/off command back and the next reading confirms it.
        </p>
        <p className="muted">
          Only counts and device states travel over the network: no names, cameras or personal data.
        </p>
        {SHOTS.map((s) => <Shot key={s.file} {...s} />)}
      </div>
    </>
  )
}
