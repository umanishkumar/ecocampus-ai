# 3-Minute Demo Script & Judge Q&A (CodeRed'26 · PS09)

## Pre-demo checklist (30 seconds before judges arrive)
1. Start the app cleanly offline:
   ```bat
   cd "C:\vs code\smart-campus"
   run.bat demo
   ```
   *(If Packet Tracer is connected on the same LAN, run `run.bat` instead and point Person 1's board to `http://<your-ip>:8000`.)*
2. Reset any old rehearsal data so the story starts fresh:
   - In PowerShell: `Invoke-RestMethod -Method Post http://localhost:8000/admin/reset`
   - Or click through once with **Dry run** checked, then uncheck **Dry run** before the live judge run.
3. Open **http://localhost:8000** on the **Overview** tab. Wait ~8 seconds for `Lab 2` to send 3 empty readings with the AC on.

---

## 3-Minute Live Demo Script

### 0:00 – 0:30 · The Problem & Live Overview
- **Show:** **Overview** tab (`http://localhost:8000`).
- **Say:**
  > "Campuses waste huge amounts of electricity when ACs, fans, and lights stay on in empty rooms after classes end. Our Smart Campus system monitors 5 rooms in D-Block in real time—here you can see live occupancy, simulated outside weather, equipment running and idle time, and today's timetable."
- **Point out:** The header badges (**Live (Packet Tracer)**, **Packet Tracer online**, **₹ saved so far**), and **Lab 2** showing **Empty** with **AC ON** (1.50 kW) while no class is running.

### 0:30 – 1:05 · Digital Twin & What-If Simulation
- **Click:** **Digital twin** tab.
- **Action:** Click **Lab 2** (highlighted red as *Wastage alert*) → uncheck **AC** in the **Room simulator** → click **Simulate floor** for `labs` at `17:00`.
- **Say:**
  > "Our Digital Twin maps the entire D-Block floor live. Clicking Lab 2 lets an operator preview turning off the AC for 2 hours—showing exact projected kWh, rupee, and CO₂ savings before touching real hardware. We can also simulate campus-wide policies like shutting off all labs at 5 PM."

### 1:05 – 1:50 · Smart Alerts → Safe Approval → Confirmed Savings
- **Click:** **Alerts** tab (show open alert for Lab 2 AC), then **Recommendations** tab.
- **Point out:** The context tags (`After class` / `Often left on` / weather context) and kWh / ₹ / kg CO₂ impact.
- **Click:** **Approve** on Lab 2's recommendation.
- **Say:**
  > "Nothing turns off automatically without human approval—and we never disturb a running class because the server checks the timetable first. When I click Approve, the server checks that the reading is fresh and the room is still empty, queues the command, and re-checks motion again when the board collects it. Watch the fake Packet Tracer terminal—and now look at Overview/Savings: the next reading confirms the AC is OFF, and the saving moves from pending to confirmed."
- **Click:** **Audit log** tab briefly to show the `sent` command with timestamp and approver.

### 1:50 – 2:25 · Before vs. After Impact & Forecast Resilience
- **Click:** **Savings** tab.
- **Say:**
  > "For facility managers and judges, Savings shows both our live confirmed actions and a clear Before vs. After impact comparison against an unmanaged baseline."
- **Click:** **Forecast** tab.
- **Say:**
  > "And if the campus network or sensors drop, the system never goes blank—it switches cleanly to Replay mode using historical data and forecasts the next 6 hours."

### 2:25 – 3:00 · Offline AI Chatbot & Wrap-up
- **Click:** **Chat** tab.
- **Action:** Ask `"Which room wasted the most today?"` or type a typo like `"wat is the curnt powr usge?"`, then `"Can you turn it off?"`.
- **Say:**
  > "Our assistant runs locally via Ollama (`campus-bot`) with an automatic offline template fallback. It handles live data, follow-ups, and typos, strictly blocks hallucinated numbers, and refuses to switch devices directly—only an admin clicking Approve can trigger a command. Everything runs locally and offline with zero cloud dependency."

---

## Likely Judge Questions & Answers

1. **How does a sensor reading turn into a device switching off?**
   - The board (Packet Tracer / `fake_sensor.py`) posts JSON (`room_id`, `temperature`, `motion`, `light_on`, `fan_on`, `ac_on`) to `POST /reading`. The server stores it in SQLite, runs wastage detection, skips rooms that have a class running or starting within 15 minutes, and creates a recommendation. When an admin clicks **Approve**, the board picks up the command via `GET /command/next` (or push) and turns the device off; the next reading confirms it and logs confirmed savings.

2. **What stops a wrong command from turning off lights or AC while students are inside?**
   - Four layers of safety:
     1. **Timetable guard:** No alerts are raised during a class or within 15 minutes before it starts.
     2. **Human approval + Dry run:** Nothing is sent unless an admin clicks **Approve** (and **Dry run** lets you rehearse without actuating).
     3. **Freshness + double motion check:** `POST /approve` refuses (`409`) if motion is detected or the reading is older than 30 seconds; `GET /command/next` checks motion and freshness a second time right when the board collects the command.
     4. **Command TTL + Audit log:** Uncollected commands expire after 60 seconds, and every decision (`sent`, `refused`, `expired`, `dry_run`) is permanently logged in **Audit log**.

3. **What happens if the Wi-Fi / internet drops or Ollama is turned off?**
   - The entire dashboard, FastAPI server, SQLite database, replay CSVs, and chatbot templates are 100% local and offline. If Ollama is off or produces an ungrounded number, `llm.py` and `chat.py` fall back immediately to verified template responses from SQLite. If Packet Tracer disconnects, the header switches to **Packet Tracer offline / Replay (Simulated)** and queued commands expire safely after 60 seconds instead of firing late.

4. **How do you prevent the AI chatbot from hallucinating fake energy numbers?**
   - The chatbot first computes exact facts from SQLite/config. `llm.py` enforces a strict guard: any number, `(number, unit)` pair (e.g., `kWh`, `kW`, `Rs`, `kg`), or room name not present in the server's `FACTS` is rejected (including numbers echoed from the user's own question), triggering the deterministic fallback.

5. **How do you protect privacy?**
   - We only collect binary motion (`occupied` / `empty`), temperature, and device switch states—no cameras, microphones, student IDs, or personal data ever cross the network or enter the database.

6. **How would this scale to an entire university campus?**
   - Rooms and device power ratings live in `backend/config.py`. Each building/block can run this lightweight FastAPI service at the edge (or point all boards with `X-Device-Key` to a central server backed by PostgreSQL instead of SQLite) without changing the board firmware or API contract.

7. **How do your teammates' ML and energy modules plug in?**
   - Through a clean team contract (`docs/CONTRACT.md`) and `backend/integrations.py`. Person 3 drops `ml/api.py` and Person 4 drops `energy/api.py`; `integrations.py` auto-loads them, validates every return shape at runtime, and falls back to safe baselines if any teammate function throws an error (`GET /integrations` and `/integrations/details` show live status).
