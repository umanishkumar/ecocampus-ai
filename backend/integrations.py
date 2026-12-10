"""
The five functions you import from teammates - with FAKE fallbacks.

How it works: this file tries to import the real function. If the teammate's
file is not there yet (or crashes on import) it uses the fake one below, so you
never wait. Open GET /integrations to see which are real and which are fake.

Teammates must create:
    ml/api.py      -> forecast, detect_wastage, recommend        (Person 3)
    energy/api.py  -> room_power, what_if                        (Person 4)
Return shapes are in docs/CONTRACT.md.
"""
import importlib
import pathlib
import sys
from datetime import datetime, timedelta

from config import CO2_KG_PER_KWH, DEVICE_KW, ROOMS, TARIFF_RS_PER_KWH

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------- fakes
def _fake_forecast(building: str, hours: int):
    """Expected kWh for each of the next `hours` hours."""
    import replay  # baseline model: average of the same clock hour over past days
    seen = replay.window()
    last = datetime.fromisoformat(seen[-1]["timestamp"])
    history = [p for p in replay.DATA if p["timestamp"] <= seen[-1]["timestamp"]]
    out = []
    for i in range(1, hours + 1):
        hour = (last + timedelta(hours=i)).hour
        same = [p["actual"] for p in history if datetime.fromisoformat(p["timestamp"]).hour == hour]
        out.append(round(sum(same) / len(same), 2))
    return out


def _fake_detect_wastage(readings: list):
    """Alert when a room had no motion in its last 3 readings but a device is on.
    `readings` = recent readings (dicts), oldest first, any rooms mixed."""
    by_room = {}
    for r in readings:
        by_room.setdefault(r["room_id"], []).append(r)
    alerts = []
    for room_id, rs in by_room.items():
        last3 = rs[-3:]
        if len(last3) < 3 or any(x["motion"] for x in last3):
            continue
        latest = last3[-1]
        name = ROOMS.get(room_id, {}).get("name", f"Room {room_id}")
        for dev in ("ac", "fan", "light"):
            if latest.get(f"{dev}_on"):
                alerts.append({
                    "room_id": room_id,
                    "device": dev,
                    "type": "empty_room_device_on",
                    "message": f"{name}: {dev.upper()} is on but the room has been empty for 3 readings",
                })
    return alerts


def _fake_recommend(alert: dict):
    kw = DEVICE_KW.get(alert["device"], 0.1)
    hours = min(2.0, alert.get("free_hours", 2.0))  # at most 2 h, less if a class is coming
    kwh = round(kw * hours, 3)
    return {
        "action": "off",
        "kwh": kwh,
        "rupees": round(kwh * TARIFF_RS_PER_KWH, 2),
        "co2": round(kwh * CO2_KG_PER_KWH, 3),
        "reason": f"No motion detected; {alert['device']} draws about {kw} kW. "
                  f"Switching off saves about {kwh} kWh over the next {hours} hours.",
    }


def _fake_room_power(reading: dict):
    return round(sum(DEVICE_KW[d] for d in ("light", "fan", "ac") if reading.get(f"{d}_on")), 3)


def _fake_what_if(scenario: dict):
    """scenario = {"target": "labs"|"classrooms"|"all", "off_hour": 17}"""
    target = scenario.get("target", "all")
    off_hour = int(scenario.get("off_hour", 17))
    wanted = {"labs": "lab", "classrooms": "classroom"}.get(target)
    n = sum(1 for r in ROOMS.values() if wanted is None or r["type"] == wanted)
    idle_kw = 2.0  # AC + lights + fans left running per room
    base = n * idle_kw * 8                       # runs 13:00-21:00 by default
    new = n * idle_kw * max(0, off_hour - 13)    # switched off at off_hour
    def pack(k):
        return {"kwh": round(k, 2), "rupees": round(k * TARIFF_RS_PER_KWH, 2),
                "co2": round(k * CO2_KG_PER_KWH, 2)}
    return {"baseline": pack(base), "new": pack(new), "rooms": n, "scenario": scenario}


# ---------------------------------------------------------------- loader
def _load(module: str, name: str, fake):
    try:
        fn = getattr(importlib.import_module(module), name)
        return fn, "real"
    except Exception as e:  # missing file, missing function, crash on import
        if not isinstance(e, (ModuleNotFoundError, AttributeError)):
            print(f"[integrations] {module}.{name} failed to import ({e!r}); using fake")
        return fake, "fake"


forecast, _s1 = _load("ml.api", "forecast", _fake_forecast)
detect_wastage, _s2 = _load("ml.api", "detect_wastage", _fake_detect_wastage)
recommend, _s3 = _load("ml.api", "recommend", _fake_recommend)
room_power, _s4 = _load("energy.api", "room_power", _fake_room_power)
what_if, _s5 = _load("energy.api", "what_if", _fake_what_if)

STATUS = {
    "forecast (Person 3)": _s1,
    "detect_wastage (Person 3)": _s2,
    "recommend (Person 3)": _s3,
    "room_power (Person 4)": _s4,
    "what_if (Person 4)": _s5,
}
