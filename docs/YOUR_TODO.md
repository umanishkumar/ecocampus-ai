# Person 2: what is already done, and what YOU do

## Already built in this zip (tested)
- FastAPI server with every endpoint from the workflow, SQLite with the 5 tables, CORS
- Control loop: Approve → safety checks → command (polling default, push optional) → new reading confirms → savings
- Safety: no send without Approve, audit log, refuse on motion, dry-run switch
- Fake teammate functions (auto-replaced by real ones), fake sensor that also behaves like the board
- Replay mode (play / pause / reset / speed), chatbot with template answers + suggestion buttons
- React dashboard: Overview, Forecast, Alerts, Recommendations, What-if, Savings, Network, Chat, Audit log
  plus extras: Live/Replay badge, Packet Tracer online/offline badge, ₹-saved ticker, dry-run switch, dark mode (auto)
- `run.bat` / `run.sh` one-command start, README, test that runs the full story 3 times

## Your checklist, in order

### Day 1 (Stage 1-2)
1. Install Python 3.10/3.11, Node.js (LTS), Git.
2. Unzip, `cd smart-campus`, run `git init`, create a GitHub repo, `git add . && git commit`, push, invite the team.
3. Run `run.bat demo` (Windows) or `./run.sh demo`. Open http://localhost:8000 and http://localhost:8000/docs.
   **Done when:** a teammate clones the repo and sees /docs.
4. Send `docs/CONTRACT.md` to Persons 1, 3, 4. Agree: room ids, JSON fields, polling vs push.
5. Replace the placeholder team names in `README.md`.

### Day 2-3 (Stage 3-4: make it yours)
6. Read `backend/main.py` once, top to bottom (about 300 lines): a judge may ask you to explain it.
7. In /docs, click through every endpoint. Run the test: `cd backend && pip install -r requirements-dev.txt && python -m pytest -q`.
8. Tell Person 1 the server's IP address (`ipconfig`). Test with the curl commands in `packet-tracer/README.md`.
   Start with **polling**. Only try push (`POST /settings {"mode":"push","push_url":"..."}`) if Person 1 prefers it.
9. Ask Person 3 for `ml/api.py` and the replay CSV, Person 4 for `energy/api.py`.
   Check `http://localhost:8000/integrations`: each line flips from `fake` to `real`.
   If their return shapes differ, change `backend/integrations.py`, not their code.

### Day 3-5 (Stage 5-7: polish)
10. Screenshots from Person 1 → `frontend/public/network/` (names in `Network.jsx`). Edit the explanation text on that page.
11. Replay: swap in the real CSV. If the chart moves too fast or slow, change `REPLAY_STEPS_PER_SECOND` in `backend/config.py`.
12. Chatbot: add template questions your demo will use in `backend/chat.py`. Keep numbers coming from the DB.
    (Optional LLM: only re-word inside `polish()`; the template fallback must keep working offline.)
13. Tune tariff / CO₂ factor / device kW in `backend/config.py` together with Person 4.

### Day 5-6 (Stage 8: join, test, record)
14. Rehearse the story: `POST /admin/reset`, start the board (or fake sensor), empty room → AC on → alert → advice →
    Approve → AC off → savings. Repeat 5 times without any manual fix. Use "Dry run" for first rehearsals.
15. Rehearse failure: stop the board → badge turns "Packet Tracer offline" / "Replay (Kaggle)", show the Forecast replay.
16. Record the backup demo video (screen recording of the whole story).
17. Test `run.bat` on a fresh machine **with Wi-Fi off** after the first install. This is your offline proof.

## If you fall behind, cut in this order
extras → chatbot (keep template buttons) → WebSockets (already polling) → extra pages.
Never cut: `/reading`, `/rooms`, the Approve flow, Overview page, the backup video.

## Judge Q&A cheat-sheet
1. **Reading to dashboard?** Board → `POST /reading` → SQLite → detection → dashboard polls `/rooms` every 2 s.
2. **How does it switch off, what stops a wrong command?** Admin must click Approve; server re-checks the room for motion;
   everything is logged in the audit log; dry-run for rehearsal; the board only obeys commands from the server.
3. **Network drops?** Dashboard flips to Replay (Kaggle) badge; polling design means the board just retries, and commands stay queued.
4. **Scale to a campus?** Same API per building: add rooms in config, swap SQLite for PostgreSQL, boards unchanged, one server per
   building feeding a central dashboard.
5. **Privacy?** Only counts, device states and temperature. No cameras, names or personal data.
