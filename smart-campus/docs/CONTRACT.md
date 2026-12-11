# Team contract: formats everyone codes against

Share this file with the whole team on day one. Do not change it without telling Person 2.

## Rooms
`room_id` is an integer 1-5: 1 Lab 1, 2 Lab 2, 3 Classroom 1, 4 Classroom 2, 5 Library.
(Edit `backend/config.py` to change names or add rooms.)

## Person 1 → server: reading (every 2-5 seconds, per room)
`POST http://<server-ip>:8000/reading`
```json
{"room_id": 2, "timestamp": "2026-03-02T10:15:00", "temperature": 27.5,
 "motion": false, "light_on": true, "fan_on": false, "ac_on": true}
```
`timestamp` is optional (the server fills it in). Booleans can be `true/false`.

## Server → Person 1: command
`{"room_id": 2, "device": "ac", "action": "off"}`   (`device`: light | fan | ac, `action`: on | off)

Delivery, agree one with Person 1:
1. **Polling (default, most reliable):** the board calls `GET http://<server-ip>:8000/command/next?room=2`
   every 2-3 s. Reply is `{"command": null}` or `{"command": {"id":7,"room_id":2,"device":"ac","action":"off"}}`.
2. **Push:** server `POST`s the command JSON to the board's URL. Enable with
   `POST /settings {"mode":"push","push_url":"http://<board>:8080/command"}` (or env `PT_MODE=push PT_PUSH_URL=...`).
   If the push fails the command stays queued, so polling still works as a backup.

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
