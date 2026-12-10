# Smart Campus (PS09) · Team D-Block · CODERED'26

AI-assisted energy monitoring for a campus. Rooms report to a server; the server finds wastage,
suggests actions with kWh / ₹ / CO₂ impact, and an admin approves them. An approved command goes
back to Cisco Packet Tracer and the device switches off.

**Team:** Person 1 (Packet Tracer) · Person 2 (server + dashboard) · Person 3 (forecast, alerts, advice) · Person 4 (energy numbers, what-if)
*(replace with real names)*

## Run it (one command)

Needs Python 3.10+ and Node.js 18+.

| OS | Command |
|----|---------|
| Windows | `run.bat` &nbsp;·&nbsp; `run.bat demo` |
| Mac/Linux | `./run.sh` &nbsp;·&nbsp; `./run.sh demo` |

Then open **http://localhost:8000** (dashboard) and **http://localhost:8000/docs** (API).
`demo` also starts the fake sensor, so you can see everything without Packet Tracer.
After the first run it works fully offline.

### Manual / development mode
```bash
# terminal 1 - server
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# terminal 2 - fake sensor (acts like Packet Tracer, also obeys commands)
cd backend && python fake_sensor.py

# terminal 3 - dashboard with hot reload (http://localhost:5173)
cd frontend && npm install && npm run dev
```
Tests: `cd backend && pip install -r requirements-dev.txt && python -m pytest -q`

## Folders
| Folder | Owner | What goes there |
|--------|-------|-----------------|
| `backend/` | Person 2 | FastAPI server, SQLite DB, replay, chatbot, fake sensor |
| `frontend/` | Person 2 | React dashboard (Vite + Plotly) |
| `ml/` | Person 3 | `api.py` with `forecast`, `detect_wastage`, `recommend` |
| `energy/` | Person 4 | `api.py` with `room_power`, `what_if` |
| `packet-tracer/` | Person 1 | `.pkt` file, board code, screenshots |
| `docs/` | Person 2 | `CONTRACT.md` (formats), `YOUR_TODO.md` |

## Endpoints
| Endpoint | What it does |
|----------|--------------|
| `POST /reading` | Receive a Packet Tracer reading, store it, run wastage detection |
| `GET /rooms` | Latest status of every room |
| `GET /forecast` | Forecast vs actual (replay window) |
| `GET /alerts` | Wastage alerts |
| `GET /recommendations` | Ranked advice with kWh, ₹, CO₂, reason |
| `POST /approve` | Approve → safety checks → command queued/pushed |
| `POST /reject` | Reject and save the choice |
| `GET /command/next?room=2` | Board polls for a waiting command |
| `GET /commands` | Audit log of every command |
| `POST /whatif` | Scenario: baseline vs new |
| `GET /savings` | Confirmed savings, baseline vs actual |
| `GET /replay`, `POST /replay/control` | Replay state; play / pause / reset / speed |
| `POST /chat`, `GET /chat/suggestions` | Chatbot (templates, works offline) |
| `GET /status` | Live vs Replay, Packet Tracer online/offline, dry-run |
| `GET/POST /settings` | Dry run, push/polling mode, push URL |
| `GET /integrations` | Which teammate functions are real vs fake |
| `POST /admin/reset` | Wipe live data between rehearsals |

## Safety rules (built in)
- Nothing is sent without an explicit Approve.
- Every command is logged with time, room, status and who approved it (Audit log page).
- A command is refused if the room shows motion (or has no reading).
- Optional **Dry run** switch (header checkbox): approvals are logged but nothing is sent.

## How a reading reaches the dashboard
Board → `POST /reading` → SQLite → wastage detection → `/rooms`, `/alerts`, `/recommendations`
→ dashboard polls every 2-3 s. Only counts and device states are stored: no personal data.
