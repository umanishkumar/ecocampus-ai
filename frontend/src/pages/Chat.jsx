import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api.js'

const FALLBACK = [
  'Which room wasted the most today?',
  'What is the top recommendation?',
  'What if we switch off labs at 5 pm?',
  'How much have we saved?',
]

function ActionCard({ card, state, onAct }) {
  const done = state?.done
  return (
    <div className="chat-action">
      <div className="chat-action-head">
        <strong>⚡ {card.room_name}: {card.device.toUpperCase()} {card.action}</strong>
        <span className={`badge ${
          done === 'approved' ? 'b-on' : done === 'refused' ? 'b-off' : done === 'rejected' ? 'b-grey' : 'b-replay'
        }`}>
          {done || 'Pending approval'}
        </span>
      </div>
      <div className="metric-pills">
        <span className="metric-pill">{card.kwh} kWh</span>
        <span className="metric-pill">₹ {card.rupees}</span>
        <span className="metric-pill">{card.co2} kg CO₂</span>
      </div>
      <div className="muted" style={{ fontSize: 12.5, marginBottom: 8 }}>{card.reason}</div>
      {!done && (
        <div className="inline">
          <button className="btn ok" disabled={state?.busy} onClick={() => onAct(card.id, 'approve')}>
            {state?.busy ? 'Checking…' : 'Approve & Queue'}
          </button>
          <button className="btn no" disabled={state?.busy} onClick={() => onAct(card.id, 'reject')}>
            Reject
          </button>
        </div>
      )}
      {state?.msg && (
        <div className={state.ok ? 'muted' : 'err'} style={{ fontSize: 12.5, marginTop: 6 }}>
          {state.msg}
        </div>
      )}
    </div>
  )
}

export default function Chat() {
  const [msgs, setMsgs] = useState([
    {
      who: 'bot',
      text: 'Hi! Ask about power use, alerts, advice, savings, timetable, weather, or what-if scenarios. When there is a pending recommendation, you can approve it safely right from chat.',
    },
  ])
  const [chips, setChips] = useState(FALLBACK)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [cardState, setCardState] = useState({})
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
      setMsgs((x) => [...x, { who: 'bot', text: r.answer, source: r.source, action_cards: r.action_cards || [] }])
    } catch {
      setMsgs((x) => [...x, { who: 'bot', text: 'Server not reachable right now.' }])
    } finally {
      setBusy(false)
    }
  }

  const handleCardAction = async (recId, what) => {
    setCardState((s) => ({ ...s, [recId]: { busy: true } }))
    try {
      const body = what === 'approve'
        ? { recommendation_id: recId, approved_by: 'chat-admin' }
        : { recommendation_id: recId, rejected_by: 'chat-admin' }
      const res = await post(`/${what}`, body)
      setCardState((s) => ({
        ...s,
        [recId]: {
          busy: false,
          done: what === 'approve' ? 'approved' : 'rejected',
          ok: true,
          msg: what === 'approve' ? `Command ${res.status}: ${res.detail}` : 'Recommendation rejected.',
        },
      }))
    } catch (e) {
      setCardState((s) => ({
        ...s,
        [recId]: {
          busy: false,
          done: 'refused',
          ok: false,
          msg: e.message,
        },
      }))
    }
  }

  return (
    <>
      <h2>Chat assistant</h2>
      <div className="card">
        <div className="chat">
          {msgs.map((m, i) => (
            <div key={i} className={`msg ${m.who}`}>
              <div>{m.text}</div>
              {m.action_cards?.map((card) => (
                <ActionCard
                  key={`${i}-${card.id}`}
                  card={card}
                  state={cardState[card.id]}
                  onAct={handleCardAction}
                />
              ))}
              {m.source && (
                <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>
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
        <form className="inline chat-form" onSubmit={(e) => { e.preventDefault(); send(text) }}>
          <input type="text" style={{ flex: 1 }} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ask a question or request top recommendation…" />
          <button className="btn go" type="submit" disabled={busy}>{busy ? 'Thinking…' : 'Send'}</button>
        </form>
      </div>
    </>
  )
}
