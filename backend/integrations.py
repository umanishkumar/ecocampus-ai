"""
The five functions you import from teammates - with validation and FAKE fallbacks.

How it works: this file tries to import the real function. If the teammate's
file is not there yet (or crashes on import) it uses the fake one below, so you
never wait. At runtime, every teammate output is validated against docs/CONTRACT.md;
if a teammate function crashes or returns an invalid shape, the error is recorded
and the fake fallback runs so the server never breaks.
Open GET /integrations to see which are real and which are fake.

Teammates must create:
    ml/api.py      -> forecast, detect_wastage, recommend        (Person 3)
    energy/api.py  -> room_power, what_if                        (Person 4)
Return shapes are in docs/CONTRACT.md.
"""
import importlib
import math
import pathlib
import sys
from datetime import datetime, timedelta

from config import CO2_KG_PER_KWH, DEVICE_KW, DEVICES, ROOMS, TARIFF_RS_PER_KWH

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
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


# ---------------------------------------------------------------- validators
def _num(val, name="value") -> float:
    if isinstance(val, bool):
        raise ValueError(f"{name} must be numeric, got bool")
    f = float(val)
    if not math.isfinite(f) or f < 0:
        raise ValueError(f"{name} must be finite and >= 0, got {val!r}")
    return f


def _val_forecast(res, _building: str, hours: int):
    if not isinstance(res, (list, tuple)) or len(res) < hours:
        raise ValueError(f"forecast must return at least {hours} numbers, got {type(res).__name__}")
    return [round(_num(v, f"forecast[{i}]"), 2) for i, v in enumerate(res[:hours])]


def _val_detect_wastage(res, _readings: list):
    if not isinstance(res, (list, tuple)):
        raise ValueError(f"detect_wastage must return a list, got {type(res).__name__}")
    out = []
    for i, a in enumerate(res):
        if not isinstance(a, dict):
            raise ValueError(f"alert[{i}] must be a dict")
        rid = a.get("room_id")
        if isinstance(rid, bool):
            raise ValueError(f"alert[{i}].room_id must be int")
        rid = int(rid)
        if rid not in ROOMS:
            raise ValueError(f"alert[{i}].room_id {rid} not in ROOMS")
        dev = a.get("device")
        if dev not in DEVICES:
            raise ValueError(f"alert[{i}].device {dev!r} not in DEVICES")
        msg = str(a.get("message") or "").strip()
        if not msg:
            raise ValueError(f"alert[{i}].message is required")
        out.append({
            "room_id": rid,
            "device": dev,
            "type": str(a.get("type") or "wastage"),
            "message": msg,
        })
    return out


def _val_recommend(res, _alert: dict):
    if not isinstance(res, dict):
        raise ValueError(f"recommend must return a dict, got {type(res).__name__}")
    action = res.get("action")
    if action not in ("on", "off"):
        raise ValueError(f"recommend.action must be 'on' or 'off', got {action!r}")
    reason = str(res.get("reason") or "").strip()
    if not reason:
        raise ValueError("recommend.reason must be non-empty")
    return {
        "action": action,
        "kwh": round(_num(res.get("kwh"), "kwh"), 3),
        "rupees": round(_num(res.get("rupees"), "rupees"), 2),
        "co2": round(_num(res.get("co2"), "co2"), 3),
        "reason": reason,
    }


def _val_room_power(res, _reading: dict):
    return round(_num(res, "room_power"), 3)


def _val_what_if(res, scenario: dict):
    if not isinstance(res, dict):
        raise ValueError(f"what_if must return a dict, got {type(res).__name__}")
    out = dict(res)
    for key in ("baseline", "new"):
        block = res.get(key)
        if not isinstance(block, dict):
            raise ValueError(f"what_if.{key} must be a dict")
        out[key] = {
            "kwh": round(_num(block.get("kwh"), f"{key}.kwh"), 2),
            "rupees": round(_num(block.get("rupees"), f"{key}.rupees"), 2),
            "co2": round(_num(block.get("co2"), f"{key}.co2"), 2),
        }
    out.setdefault("scenario", scenario)
    return out


# ---------------------------------------------------------------- loader + safe wrapper
STATUS = {}
DETAILS = {}


def _copy_args(args):
    copied = []
    for a in args:
        if isinstance(a, dict):
            copied.append(dict(a))
        elif isinstance(a, list):
            copied.append([dict(x) if isinstance(x, dict) else x for x in a])
        else:
            copied.append(a)
    return copied


def _load(label: str, module: str, name: str, fake, validator):
    try:
        mod = importlib.import_module(module)
        fn = getattr(mod, name)
        if not callable(fn):
            raise TypeError(f"{module}.{name} is not callable")
    except Exception as e:  # missing file, missing function, crash on import
        err = None if isinstance(e, (ModuleNotFoundError, AttributeError)) else repr(e)
        if err:
            print(f"[integrations] {module}.{name} failed to import ({err}); using fake")
        DETAILS[label] = {"status": "fake", "last_error": err, "fallbacks": 0}
        return fake, "fake"

    DETAILS[label] = {"status": "real", "last_error": None, "fallbacks": 0}

    def safe_fn(*args, **kwargs):
        try:
            res = fn(*_copy_args(args), **kwargs)
            return validator(res, *args)
        except Exception as e:
            DETAILS[label]["last_error"] = repr(e)
            DETAILS[label]["fallbacks"] += 1
            print(f"[integrations] {module}.{name} runtime/output error ({e!r}); using fake")
            return fake(*args, **kwargs)

    return safe_fn, "real"


def reload():
    """Reload teammate modules (ml.api, energy.api) and refresh bindings."""
    global forecast, detect_wastage, recommend, room_power, what_if
    for mod_name in ("ml.api", "ml", "energy.api", "energy"):
        if mod_name in sys.modules:
            try:
                importlib.reload(sys.modules[mod_name])
            except Exception:
                pass
    forecast, s1 = _load("forecast (Person 3)", "ml.api", "forecast", _fake_forecast, _val_forecast)
    detect_wastage, s2 = _load("detect_wastage (Person 3)", "ml.api", "detect_wastage", _fake_detect_wastage, _val_detect_wastage)
    recommend, s3 = _load("recommend (Person 3)", "ml.api", "recommend", _fake_recommend, _val_recommend)
    room_power, s4 = _load("room_power (Person 4)", "energy.api", "room_power", _fake_room_power, _val_room_power)
    what_if, s5 = _load("what_if (Person 4)", "energy.api", "what_if", _fake_what_if, _val_what_if)
    STATUS.clear()
    STATUS.update({
        "forecast (Person 3)": s1,
        "detect_wastage (Person 3)": s2,
        "recommend (Person 3)": s3,
        "room_power (Person 4)": s4,
        "what_if (Person 4)": s5,
    })
    return STATUS


reload()
