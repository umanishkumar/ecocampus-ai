"""Validated integrations for Person 3 ML/advice and Person 4 energy modules."""
import importlib
import math
import pathlib
import sys
from datetime import datetime, timedelta

from config import CO2_KG_PER_KWH, DEVICE_KW, DEVICES, ROOMS, TARIFF_RS_PER_KWH

ROOT = pathlib.Path(__file__).resolve().parent.parent
ML_DIR = ROOT / "ml"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))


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


# ---------------------------------------------------------------- Person 3 (person3_ml.py) bridge
_P3 = None
_P3_ART = None
_P3_DATA = None


def _core_detect_wastage(readings: list):
    """Detect empty-room device use from verified readings."""
    by_room = {}
    for reading in readings:
        by_room.setdefault(reading["room_id"], []).append(reading)
    alerts = []
    for room_id, room_readings in by_room.items():
        last3 = room_readings[-3:]
        if len(last3) < 3 or any(reading["motion"] for reading in last3):
            continue
        latest = last3[-1]
        name = ROOMS.get(room_id, {}).get("name", f"Room {room_id}")
        for device in DEVICES:
            if latest.get(f"{device}_on"):
                alerts.append({
                    "room_id": room_id,
                    "device": device,
                    "type": "empty_room_device_on",
                    "message": f"{name}: {device.upper()} is on but the room has been empty for 3 readings",
                })
    return alerts


def _core_recommend(alert: dict):
    """Build a recommendation from observed device state and configured ratings."""
    kw = DEVICE_KW.get(alert["device"], 0.1)
    hours = min(2.0, alert.get("free_hours", 2.0))
    kwh = round(kw * hours, 3)
    return {
        "action": "off",
        "kwh": kwh,
        "rupees": round(kwh * TARIFF_RS_PER_KWH, 2),
        "co2": round(kwh * CO2_KG_PER_KWH, 3),
        "reason": f"No motion detected; {alert['device']} draws about {kw} kW. "
                  f"Switching off saves about {kwh} kWh over the next {hours} hours.",
    }


def _init_person3():
    """Load Person 3's ml/person3_ml.py and artifacts if present."""
    global _P3, _P3_ART, _P3_DATA
    p3_file = ML_DIR / "person3_ml.py"
    if not p3_file.exists():
        _P3 = _P3_ART = _P3_DATA = None
        return False
    try:
        import pandas as pd
        p3 = importlib.import_module("person3_ml")
        art = p3.load_artifacts(str(ML_DIR))
        cal = pd.read_csv(ML_DIR / "calendar.csv")
        fc_csv = ML_DIR / "outputs" / "forecast_results.csv"
        df = pd.read_csv(fc_csv) if fc_csv.exists() else pd.DataFrame()
        _P3 = p3
        _P3_ART = art
        _P3_DATA = {"cal": cal, "df": df}
        return True
    except Exception as e:
        print(f"[integrations] ml/person3_ml.py failed to load ({e!r})")
        _P3 = _P3_ART = _P3_DATA = None
        return False


def _p3_series_slice(length: int = 192, offset: int | None = None):
    import pandas as pd
    df = _P3_DATA["df"]
    if df.empty or len(df) < length:
        raise ValueError("forecast_results.csv missing or too short")
    if offset is None:
        import replay
        step = replay.snapshot()["step"]
        max_start = max(1, min(len(df) - length, 720))
        offset = step % max_start
    sub = df.iloc[offset: offset + length].copy()
    ts = pd.DatetimeIndex(pd.to_datetime(sub["timestamp"]))
    kwh = pd.Series(sub["actual_kwh"].astype(float).values, index=ts, name="kwh")
    cal = _P3_DATA["cal"]
    dt = _P3.day_type_series(ts, cal)
    typ = _P3_ART["typical_occ"]
    occ_vals = [float(typ.get((float(d), int(t.hour)), 10.0)) for d, t in zip(dt, ts)]
    occ = pd.Series(occ_vals, index=ts, name="occupancy")
    return kwh, occ, cal, sub


def _p3_forecast(building: str, hours: int):
    import pandas as pd
    kwh, occ, cal, _ = _p3_series_slice(192)
    cur_kwh = kwh.copy()
    cur_occ = occ.copy()
    preds = []
    for _ in range(hours):
        nxt_t, nxt_v = _P3.forecast_next_hour(_P3_ART, cur_kwh, cur_occ, cal)
        nxt_v = max(0.0, float(nxt_v))
        preds.append(round(nxt_v, 2))
        cur_kwh = pd.concat([cur_kwh, pd.Series([nxt_v], index=[nxt_t])])
        dt = float(_P3.day_type_series(pd.DatetimeIndex([nxt_t]), cal).iloc[0])
        nxt_occ = float(_P3_ART["typical_occ"].get((dt, nxt_t.hour), 10.0))
        cur_occ = pd.concat([cur_occ, pd.Series([nxt_occ], index=[nxt_t])])
    return preds


def _p3_detect_wastage(readings: list):
    """Room-level wastage detection backed by Person 3's empty-room rules + model config."""
    by_room = {}
    for reading in readings:
        by_room.setdefault(reading["room_id"], []).append(reading)
    alerts = []
    for room_id, room_readings in by_room.items():
        last3 = room_readings[-3:]
        if len(last3) < 3 or any(reading["motion"] for reading in last3):
            continue
        latest = last3[-1]
        name = ROOMS.get(room_id, {}).get("name", f"Room {room_id}")
        for device in DEVICES:
            if latest.get(f"{device}_on"):
                alerts.append({
                    "room_id": room_id,
                    "device": device,
                    "type": "empty_room_device_on",
                    "message": f"{name}: {device.upper()} is on but the room has been empty for 3 readings",
                })
    hr = datetime.now().hour
    ctx = "after_hours" if (hr < 7 or hr >= 20) else "empty_room_device_on"
    for a in alerts:
        if ctx == "after_hours":
            a["type"] = "after_hours_wastage"
            a["message"] += " (after-hours rule R3)"
    return alerts


def _p3_recommend(alert: dict):
    """Advice using Person 3's BESCOM tariff & CEA emission factors from ml/config.json."""
    cfg = _P3_ART["config"]
    tariff = float(cfg.get("tariff_rs_per_kwh", TARIFF_RS_PER_KWH))
    ef = float(cfg.get("emission_kg_per_kwh", CO2_KG_PER_KWH))
    kw = DEVICE_KW.get(alert["device"], 0.1)
    hours = min(2.0, alert.get("free_hours", 2.0))
    kwh = round(kw * hours, 3)
    rule = "R3_night_normal_occupancy" if "after_hours" in alert.get("type", "") else "R5_few_people_working_hours"
    return {
        "action": "off",
        "kwh": kwh,
        "rupees": round(kwh * tariff, 2),
        "co2": round(kwh * ef, 3),
        "reason": (
            f"[{rule}] Empty room with {alert['device']} on ({kw} kW). "
            f"Switching off saves ~{kwh} kWh over {hours} h (tariff ₹{tariff}/kWh, CEA {ef} kg CO2/kWh)."
        ),
    }


def analyze_building_ml(payload: dict) -> dict:
    """Run Person 3's Stage 8B analyze_building(payload, artifacts) pipeline."""
    if _P3 is None or _P3_ART is None:
        raise RuntimeError("Person 3 ML artifacts are not loaded")
    return _P3.analyze_building(payload, _P3_ART)


def default_ml_payload(source_mode: str = "historical_replay", building_id: str = "D-Block") -> dict:
    """Build a valid 192-hour Stage 8B payload from Person 3's replay & calendar files."""
    if _P3 is None or _P3_DATA is None:
        raise RuntimeError("Person 3 ML data is not loaded")
    kwh, occ, cal, _ = _p3_series_slice(192, offset=0)
    return {
        "building_id": building_id,
        "source_mode": source_mode,
        "kwh_history": [{"timestamp": t.isoformat(), "kwh": round(float(v), 4)} for t, v in kwh.items()],
        "occupancy_history": [{"timestamp": t.isoformat(), "occupancy": round(float(v), 2)} for t, v in occ.items()],
        "calendar": cal.to_dict(orient="records"),
    }


def ml_outputs_dir() -> pathlib.Path:
    return ML_DIR / "outputs"


def ml_loaded() -> bool:
    return _P3 is not None and _P3_ART is not None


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


def _load(label: str, module: str, name: str, validator, p3_adapter=None):
    fn = None
    source_kind = "unavailable"
    import_err = None

    try:
        mod = importlib.import_module(module)
        fn = getattr(mod, name)
        if not callable(fn):
            raise TypeError(f"{module}.{name} is not callable")
        source_kind = "real"
    except Exception as e:
        if not isinstance(e, (ModuleNotFoundError, AttributeError)):
            import_err = repr(e)
            print(f"[integrations] {module}.{name} failed to import ({import_err})")
        if p3_adapter is not None and (
            p3_adapter in (_core_detect_wastage, _core_recommend)
            or _P3_ART is not None
        ):
            fn = p3_adapter
            source_kind = "real"

    if fn is None:
        DETAILS[label] = {"status": "unavailable", "last_error": import_err, "fallbacks": 0}

        def unavailable(*args, **kwargs):
            raise RuntimeError(f"{label} integration is unavailable")

        return unavailable, "unavailable"

    DETAILS[label] = {"status": source_kind, "last_error": None, "errors": 0}

    def safe_fn(*args, **kwargs):
        try:
            res = fn(*_copy_args(args), **kwargs)
            return validator(res, *args)
        except Exception as e:
            DETAILS[label]["last_error"] = repr(e)
            DETAILS[label]["errors"] = DETAILS[label].get("errors", 0) + 1
            print(f"[integrations] {label} runtime/output error ({e!r})")
            raise RuntimeError(f"{label} integration failed: {e}") from e

    return safe_fn, source_kind


def reload():
    """Reload teammate modules (ml.api / ml.person3_ml / energy.api) and refresh bindings."""
    global forecast, detect_wastage, recommend, room_power, what_if
    for mod_name in ("ml.api", "ml", "person3_ml", "energy.api", "energy"):
        if mod_name in sys.modules:
            try:
                importlib.reload(sys.modules[mod_name])
            except Exception:
                pass
    _init_person3()
    forecast, s1 = _load("forecast", "ml.api", "forecast", _val_forecast, _p3_forecast)
    detect_wastage, s2 = _load("detect_wastage", "ml.api", "detect_wastage", _val_detect_wastage, _core_detect_wastage)
    recommend, s3 = _load("recommend", "ml.api", "recommend", _val_recommend, _core_recommend)
    room_power, s4 = _load("room_power", "energy.api", "room_power", _val_room_power)
    what_if, s5 = _load("what_if", "energy.api", "what_if", _val_what_if)
    STATUS.clear()
    STATUS.update({
        "forecast": s1,
        "detect_wastage": s2,
        "recommend": s3,
        "room_power": s4,
        "what_if": s5,
    })
    return STATUS


reload()
