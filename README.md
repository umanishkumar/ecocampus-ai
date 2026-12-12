# Smart Campus (PS09) · Team D-Block · CODERED'26

AI-assisted sustainable energy monitoring for a campus. Rooms report occupancy, temperature, and device states to a FastAPI server; the server checks the timetable and weather, detects wastage (including rooms left on after class or repeatedly), estimates kWh / ₹ / CO₂ savings, and queues approved commands back to Cisco Packet Tracer (or `fake_sensor.py`).

**Team:** Person 1 (Packet Tracer) · Person 2 (server, database, dashboard, chatbot, integration) · Person 3 (`ml/api.py`) · Person 4 (`energy/api.py`)
*(replace with real names)*

## Run it (one command)

Needs Python 3.10+ and Node.js 18+ for the first setup. **Works 100% offline once installed.**

| OS | Command |
|----|---------|
| Windows | `run.bat` &nbsp;·&nbsp; `run.bat demo` |
| Mac/Linux | `./run.sh` &nbsp;·&nbsp; `./run.sh demo` |

Then open **http://localhost:8000** (dashboard) and **http://localhost:8000/docs** (API docs).
`demo` starts `fake_sensor.py` in a second window so you can demo the full loop without Packet Tracer.
For Cisco Packet Tracer SBC setup, follow [`packet-tracer/README.md`](packet-tracer/README.md)
and load [`packet-tracer/sbc_smart_campus.py`](packet-tracer/sbc_smart_campus.py) on each board.

### Manual / development mode
```bash
# Terminal 1 - backend server
cd backend
.venv\Scripts\python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 - fake sensor (acts like Packet Tracer, also obeys commands)
cd backend
.venv\Scripts\python fake_sensor.py

# Terminal 3 - frontend dev server (optional, hot reload at http://localhost:5173)
cd frontend && npm install && npm run dev
```

### Tests
```bash
cd backend
python -m pytest -v
```
*(If using `.venv`, install dev dependencies once with `.venv\Scripts\pip install -r requirements-dev.txt`.)*

## Local Ollama Chatbot (`campus-bot`)
The chatbot works **offline** in both modes:
- **With local Ollama:** Create the `campus-bot` model once from your local `llama3.2:1b`:
  ```bash
  cd backend
  ollama create campus-bot -f Modelfile
  ```
- **When Ollama is off (or if the model alters numbers/rooms):** Strict guards in `backend/llm.py` and `backend/chat.py` fall back automatically to deterministic live-data templates (supporting follow-ups, typos, and safety refusals).

## Dashboard pages
- **Overview:** Live occupancy, simulated outside weather, equipment running/idle hours, room cards with schedules & repeat-wastage badges, and today's timetable.
- **Digital twin:** Interactive D-Block floor map with live room states, virtual per-room device simulator, and floor-level what-if policy simulator.
- **Forecast:** Replay vs. forecast chart with Play / Pause / Reset / Speed controls.
- **Alerts:** Live wastage alerts with `All` / `Open` / `Resolved` filters.
- **Recommendations:** Smart patterns (after-class & repeat wastage), context tags, and **Approve** / **Reject** controls.
- **What-if:** Scenario comparison (labs / classrooms / all rooms by shutoff hour).
- **Savings:** Judge-ready **Before vs. After** impact summary + live confirmed savings and charts.
- **Network:** Packet Tracer topology and verification screenshots (`frontend/public/network/`).
- **Chat:** Natural-language Q&A with suggestion chips, follow-ups, and offline fallback.
- **Audit log:** Full history of every `queued`, `sent`, `refused`, `expired`, `dry_run`, and `failed` command.

## Folders
| Folder | Owner | What goes there |
|--------|-------|-----------------|
| `backend/` | Person 2 | FastAPI server, SQLite DB, replay, chatbot (`Modelfile`, `chat.py`, `llm.py`), `fake_sensor.py`, tests |
| `frontend/` | Person 2 | React + Vite + Plotly dashboard (`npm run build` outputs to `frontend/dist`) |
| `ml/` | Person 3 | `api.py` with `forecast`, `detect_wastage`, `recommend` |
| `energy/` | Person 4 | `api.py` with `room_power`, `what_if` |
| `packet-tracer/` | Person 1 | `.pkt` file, board code, screenshots |
| `docs/` | Person 2 | `CONTRACT.md` (formats & auth), `DEMO_SCRIPT.md` (3-minute pitch & Q&A), `YOUR_TODO.md` |

## Key API endpoints
| Endpoint | What it does |
|----------|--------------|
| `POST /reading` | Receive a board reading (`X-Device-Key` if `DEVICE_KEY` set), store in SQLite, detect wastage |
| `POST /packet-tracer/reading` | Accept Packet Tracer SBC readings and return approved commands as plain-text tokens |
| `GET /rooms` | Latest status, schedule, running/idle hours, and power per room |
| `GET /insights` | Campus occupancy, weather, equipment runtime, today's timetable, smart patterns, and config rates |
| `GET /forecast` | Forecast vs. actual (replay window) + next 6 hours |
| `GET /alerts` | Wastage alerts (`status=all|open|resolved`) |
| `GET /recommendations` | Ranked advice with kWh, ₹, CO₂, reason, and context tags |
| `POST /approve` | Admin action (`X-Admin-Key` if `ADMIN_KEY` set) → freshness + motion safety checks → queue/push |
| `POST /reject` | Reject a recommendation and record who decided |
| `GET /command/next?room=2` | Board polls for waiting command (`X-Device-Key` if set); re-checks TTL, freshness & motion |
| `GET /commands` | Audit log of every command |
| `POST /whatif` | Daily before/after scenario calculation |
| `GET /savings` | Confirmed live savings + replay `before_after` summary |
| `GET /replay`, `POST /replay/control` | Replay state; play / pause / reset / speed |
| `POST /chat`, `GET /chat/suggestions` | Chatbot (`campus-bot` + offline template fallback) |
| `GET /status` | Live vs. Replay, Packet Tracer online/offline, dry-run, auth flags |
| `GET/POST /settings` | Dry run, polling/push mode, push URL |
| `GET /integrations`, `/integrations/details`, `POST /integrations/reload` | Teammate module status, error fallback diagnostics, and live reload |
| `POST /admin/reset` | Wipe live data between rehearsals |

## Safety & security built in
- **Human-in-the-loop:** Nothing is switched off without an admin clicking **Approve** (plus optional **Dry run** mode for rehearsals).
- **Double safety check:** `POST /approve` refuses (`409`) if the room has motion, no reading, or a reading older than `MAX_READING_AGE_SECONDS` (default `30` s). `GET /command/next` re-checks motion and reading freshness again right when the board collects the command.
- **Command expiry:** Uncollected queued commands expire after `COMMAND_TTL_SECONDS` (default `60` s) so stale commands never fire unexpectedly later.
- **Optional key protection:** Set `ADMIN_KEY` (protects approve, reject, settings, replay control, reload, reset) and `DEVICE_KEY` (protects `/reading`, `/command/next`, and push headers). See [docs/CONTRACT.md](docs/CONTRACT.md).
- **Privacy:** Only binary motion (`occupied`/`empty`), temperature, and device states are stored—no cameras, names, or personal data.
- **3-minute demo guide:** See [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).
