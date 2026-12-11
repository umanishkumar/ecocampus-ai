# Team contract: formats everyone codes against

Share this file with the whole team on day one. Do not change it without telling Person 2.

## Rooms
`room_id` is an integer 1-5: 1 Lab 1, 2 Lab 2, 3 Classroom 1, 4 Classroom 2, 5 Library.
(Edit `backend/config.py` to change names or add rooms.)

## Authentication (optional env keys)
- **Device endpoints** (`POST /reading`, `GET /command/next`): when `DEVICE_KEY` is set on the server, boards must send header `X-Device-Key: <DEVICE_KEY>` (missing/wrong key returns `401`). In push mode, the server sends the same `X-Device-Key` header to `push_url`.
- **Admin endpoints** (`POST /approve`, `POST /reject`, `GET/POST /settings`, `POST /replay/control`, `POST /admin/reset`): when `ADMIN_KEY` is set on the server, callers must send header `X-Admin-Key: <ADMIN_KEY>` (`401` if missing/wrong).

## Person 1 → server: reading (every 2-5 seconds, per room)
`POST http://<server-ip>:8000/reading`
Header (if `DEVICE_KEY` is enabled): `X-Device-Key: <DEVICE_KEY>`
```json
{"room_id": 2, "timestamp": "2026-03-02T10:15:00", "temperature": 27.5,
 "motion": false, "light_on": true, "fan_on": false, "ac_on": true}
```
`timestamp` is optional (the server fills it in). Booleans can be `true/false`.

## Server → Person 1: command
`{"room_id": 2, "device": "ac", "action": "off"}`   (`device`: light | fan | ac, `action`: on | off)

Delivery, agree one with Person 1:
1. **Polling (default, most reliable):** the board calls `GET http://<server-ip>:8000/command/next?room=2`
   (with `X-Device-Key` header if `DEVICE_KEY` is enabled) every 2-3 s.
   Reply is `{"command": null}` or `{"command": {"id":7,"room_id":2,"device":"ac","action":"off"}}`.
2. **Push:** server `POST`s the command JSON to the board's URL. Enable with
   `POST /settings {"mode":"push","push_url":"http://<board>:8080/command"}` (or env `PT_MODE=push PT_PUSH_URL=...`).
   If the push fails the command stays queued, so polling still works as a backup.

### Safety checks on commands
- `POST /approve` refuses (`409`) if the room has no reading, shows `motion: true`, or its latest reading is older than `MAX_READING_AGE_SECONDS` (default `30` s; override with `SC_MAX_READING_AGE`).
- `GET /command/next` re-checks reading freshness and `motion` again when collecting a queued command; if unsafe, the command is marked `refused` in `/commands` and `{"command": null}` is returned.
- Queued commands that are not collected within `COMMAND_TTL_SECONDS` (default `60` s; override with `SC_COMMAND_TTL`) automatically become `expired` and are never delivered later.

## Person 3 → `ml/api.py`
```python
def forecast(building: str, hours: int) -> list[float]
    # expected kWh for each of the next `hours` hours, e.g. [42.1, 40.3, ...]

def detect_wastage(readings: list[dict]) -> list[dict]
    # readings: recent readings, oldest first, all rooms mixed (same keys as the reading above)
    # returns: [{"room_id": 2, "device": "ac", "type": "empty_room_device_on",
    #            "message": "Lab 2: AC on but empty"}]

def recommend(alert: dict) -> dict
    # returns: {"action": "off", "kwh": 3.0, "rupees": 24.0, "co2": 2.46, "reason": "..."}
```
Replay data: put the Kaggle-based CSV at `backend/data/replay_sample.csv` with columns
`timestamp, actual_kwh, forecast_kwh, baseline_kwh` (hourly rows).

## Person 4 → `energy/api.py`
```python
def room_power(reading: dict) -> float
    # kW right now for that room

def what_if(scenario: dict) -> dict
    # scenario: {"target": "labs" | "classrooms" | "all", "off_hour": 17}
    # returns: {"baseline": {"kwh": 64, "rupees": 512, "co2": 52.5},
    #           "new":      {"kwh": 16, "rupees": 128, "co2": 13.1}}   (per day)
```

## Check it worked
Start the server and open `http://localhost:8000/integrations`: each function shows `real` or `fake`.
If a teammate's file has an error the server prints it and keeps using the fake, so nothing breaks.
Units everywhere: kWh, kW, ₹, kg CO₂.
