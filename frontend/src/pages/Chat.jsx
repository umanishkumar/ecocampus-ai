import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api.js'

const FALLBACK = [
  'Which room wasted the most today?',
  'What if we switch off labs at 5 pm?',
  'How much have we saved?',
]

export default function Chat() {
  const [msgs, setMsgs] = useState([
    { who: 'bot', text: 'Hi! Ask about power use, alerts, advice, savings or what-if scenarios. Tap a suggestion below.' },
  ])
  const [chips, setChips] = useState(FALLBACK)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const sessionId = useRef('ui-' + Math.random().toString(36).slice(2, 10))
  const end = useRef(null)

  useEffect(() => { get('/chat/suggestions').then(setChips).catch(() => {}) }, [])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [msgs])

  const send = async (m) => {
    if (!m.trim() || busy) return
    const history = msgs.slice(1).slice(-6).map((x) => ({
      role: x.who === 'user' ? 'user' : 'assistant',
      content: x.text,
    }))
    setMsgs((x) => [...x, { who: 'user', text: m }])
    setText('')
    setBusy(true)
    try {
      const r = await post('/chat', { message: m, session_id: sessionId.current, history })
      setMsgs((x) => [...x, { who: 'bot', text: r.answer, source: r.source }])
    } catch {
      setMsgs((x) => [...x, { who: 'bot', text: 'Server not reachable right now.' }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h2>Chat</h2>
      <div className="card">
        <div className="chat">
          {msgs.map((m, i) => (
            <div key={i} className={`msg ${m.who}`}>
              <div>{m.text}</div>
              {m.source && (
                <div className="muted" style={{ fontSize: 11, marginTop: 4 }}>
                  {m.source === 'ollama' ? 'campus-bot (Ollama)' : 'offline template'}
                </div>
              )}
            </div>
          ))}
          <div ref={end} />
        </div>
        <div className="chips">
          {chips.map((c) => <button key={c} disabled={busy} onClick={() => send(c)}>{c}</button>)}
        </div>
        <form className="inline" onSubmit={(e) => { e.preventDefault(); send(text) }}>
          <input type="text" style={{ flex: 1 }} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask a question…" />
          <button className="btn go" type="submit" disabled={busy}>{busy ? 'Thinking…' : 'Send'}</button>
        </form>
      </div>
    </>
  )
}
