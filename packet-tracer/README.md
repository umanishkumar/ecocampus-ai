# Cisco Packet Tracer SBC Integration (6-Classroom EcoCampus AI)

Each classroom in `coder.pkt` runs its own `SBC-PT` connected to `2960-24TT Switch0` and wired to its classroom IoT devices:
- `D1` → Light
- `D2` → Fan
- `D3` → Air Conditioner
- `D4` → Temperature Sensor
- `D5` → Motion Detector (optional manual override; timetable drives occupancy automatically)

## Classroom Mapping

| Classroom Code | Room ID | Dashboard Name | Timetable Slot | Scheduled Students |
|---|---:|---|---|---:|
| `LAB01` | 1 | Lab 1 | `09:00–12:00` | 42 |
| `C102` | 2 | Lab 2 | `09:00–11:00` | 40 |
| `C101` | 3 | Classroom 1 | `09:00–10:00` | 50 |
| `C103` | 4 | Classroom 2 | `10:00–11:00` | 35 |
| `LIB01` | 5 | Library | `09:00–13:00` | 20 |
| `C104` | 6 | Classroom 4 | `11:00–12:00` | 45 |

## Step-by-Step Setup in Packet Tracer

1. **Start the FastAPI backend** with `run.bat` (or `uvicorn main:app --host 0.0.0.0 --port 8000` from `backend/`).
2. **Find your host LAN IPv4 address** using `ipconfig` (do not use `localhost` or `127.0.0.1` inside Packet Tracer).
3. **Enable External Network Access** in Packet Tracer:
   `Options > Preferences > Miscellaneous > Enable External Network Access from All Script Modules and Device Scripts`.
4. **Add/Verify the 6th SBC in `coder.pkt`**:
   - Existing 5 SBCs (`SBCA`–`SBCE`) map to `LAB01`, `C102`, `C101`, `C103`, `LIB01`.
   - For `C104`, add a 6th `SBC-PT` (`SBC_C104`) wired to `Switch0` (FastEthernet) and to its own `Light` (`D1`), `Fan` (`D2`), `Air Conditioner` (`D3`), `Temperature Sensor` (`D4`), and `Motion Detector` (`D5`). Ensure its Ethernet interface has a valid IP on the same subnet (via DHCP or static IP).
5. **Deploy [`classroom_sensor.py`](classroom_sensor.py) onto each SBC**:
   - Open the SBC → **Programming** tab → create/edit `main.py` and paste `classroom_sensor.py`.
   - Set `BACKEND_HOST = "http://<host-ip>:8000"`.
   - Set `CLASSROOM_CODE` to `"C101"`, `"C102"`, `"C103"`, `"C104"`, `"LAB01"`, or `"LIB01"`.
   - Set `TIMETABLE_MODE`:
     - `"realtime"` for wall-clock `09:00–13:00` scheduling.
     - `"demo_cycle"` to fast-forward `08:55–13:10` (1 simulated minute per second) at any time of day.
     - `"fixed"` (e.g., `FIXED_HHMM = "09:30"`) to hold a specific time slot.
   - Start with `C101` and `C102` (2-classroom prototype), then start `C103`, `C104`, `LAB01`, and `LIB01`.

## Two-Way Communication Endpoints

- **Packet Tracer → FastAPI**: `POST /reading` every 5s (and immediately on state transitions or manual toggles) with `room_id`, `temperature`, `motion`, `occupancy_count`, `light_on`, `fan_on`, `ac_on`.
- **FastAPI → Packet Tracer**:
  - Direct control: `POST /command` with `{"room_id": "C101", "device_id": "FAN_C101", "device_type": "fan", "command": "ON"}` (`ON`, `OFF`, or `AUTO`).
  - SBC polling: `GET /command/next?room=C101` every 2s (using a separate `RealHTTPClient`), followed by `POST /command/ack`.
