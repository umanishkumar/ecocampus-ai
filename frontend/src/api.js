import { useEffect, useState } from 'react'

// In dev (npm run dev) talk to the backend on :8000. When the backend serves the
// built dashboard, use relative URLs. Override with VITE_API if needed.
export const BASE =
  import.meta.env.VITE_API ?? (import.meta.env.DEV ? `http://${location.hostname}:8000` : '')

export async function get(path) {
  const r = await fetch(BASE + path)
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function post(path, body = {}) {
  const send = () =>
    fetch(BASE + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Admin-Key': sessionStorage.getItem('adminKey') || '' },
      body: JSON.stringify(body),
    })
  let r = await send()
  if (r.status === 401) {
    sessionStorage.removeItem('adminKey')
    const key = window.prompt('Admin key')
    if (key) {
      sessionStorage.setItem('adminKey', key)
      r = await send()
      if (r.status === 401) sessionStorage.removeItem('adminKey')
    }
  }
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.detail || 'Request failed')
  return data
}

// Simple polling hook: refetch every `ms` milliseconds.
export function usePoll(path, ms = 3000) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    const load = () =>
      get(path)
        .then((d) => alive && (setData(d), setError(null)))
        .catch((e) => alive && setError(e.message))
    load()
    const id = setInterval(load, ms)
    return () => {
      alive = false
      clearInterval(id)
    }
  }, [path, ms, tick])
  return { data, error, reload: () => setTick((t) => t + 1) }
}

// One color per meaning, harmonized with Kestrel mineral/botanical palette.
export const COLORS = {
  baseline: '#6e786c', // muted olive-slate
  scenario: '#c7822b', // warm ochre
  savings: '#3e7b58', // botanical sage-emerald
}
