"""Smart Campus (PS09) - EcoCampus AI FastAPI Backend.
Run:  uvicorn main:app --reload --host 0.0.0.0 --port 8000     then open /docs
"""
import csv
import io
import json
import math
import os
import pathlib
import secrets
from datetime import datetime, timezone
from typing import Literal

import requests
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, field_validator, model_validator

import chat as chatbot
import context
import db
import integrations as ig
import replay
from config import (
    CO2_KG_PER_KWH,
    COMMAND_TTL_SECONDS,
    DEVICE_KW,
    DEVICES,
    LIVE_TIMEOUT_SECONDS,
    MAX_READING_AGE_SECONDS,
    ROOMS,
    TARIFF_RS_PER_KWH,
    resolve_room_id,
    room_code,
)

app = FastAPI(title="Smart Campus API", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
db.init()

# --------------------------------------------------------------- settings
SETTINGS = {
    "dry_run": os.environ.get("DRY_RUN", "0") == "1",      # rehearsal: log but never send
    "mode": os.environ.get("PT_MODE", "polling"),          # "polling" (safe) or "push"
    "push_url": os.environ.get("PT_PUSH_URL", ""),         # e.g. http://192.168.1.50:8080/command
}
_last_seen = {"reading": None, "poll": None}


def _age(ts):
    return None if ts is None else (datetime.now(timezone.utc) - ts).total_seconds()


def _pt_online():
    ages = [a for a in (_age(_last_seen["reading"]), _age(_last_seen["poll"])) if a is not None]
    return bool(ages) and min(ages) < LIVE_TIMEOUT_SECONDS


def _parse_pt_json_body(value):
    if isinstance(value, str):
        parsed = json.loads(value)
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed
    return value


# --------------------------------------------------------------- models
class Reading(BaseModel):
    room_id: int | str
    timestamp: str | None = None
    temperature: float
    motion: bool
    light_on: bool
    fan_on: bool
    ac_on: bool
    occupancy_count: int | None = None

    @model_validator(mode="before")
    @classmethod
    def parse_str_body(cls, value):
        return _parse_pt_json_body(value)


class PacketTracerReading(BaseModel):
    classroom: str
    motion: int = Field(ge=0, le=1023)
    temperature: int = Field(ge=0, le=1023)
    occupied: bool
    light_on: bool
    fan_on: bool
    ac_on: bool
    occupancy_count: int | None = None

    @model_validator(mode="before")
    @classmethod
    def parse_str_body(cls, value):
        return _parse_pt_json_body(value)

    @field_validator("occupied", "light_on", "fan_on", "ac_on", mode="before")
    @classmethod
    def parse_packet_tracer_boolean(cls, value):
        if isinstance(value, bool):
            return value
        if isinstance(value, int) and value in (0, 1):
            return bool(value)
        raise ValueError("must be a boolean or 0/1")


class DeviceCommandIn(BaseModel):
    room_id: int | str
    device_id: str | None = None
    device_type: str | None = None
    device: str | None = None
    command: str | None = None
    action: str | None = None
    timestamp: str | None = None
    requested_by: str = "operator"


class CommandAckIn(BaseModel):
    command_id: int
    status: Literal["executed", "failed"] = "executed"
    detail: str = ""

    @model_validator(mode="before")
    @classmethod
    def parse_str_body(cls, value):
        return _parse_pt_json_body(value)


class Approval(BaseModel):
    recommendation_id: int
    approved_by: str = "admin"


class Rejection(BaseModel):
    recommendation_id: int
    rejected_by: str = "admin"


class Scenario(BaseModel):
    target: str = "all"       # labs | classrooms | library | all
    off_hour: int = 17
    ac_temp_c: float | None = None


class ChatIn(BaseModel):
    message: str
    session_id: str | None = None
    history: list[dict] | None = None


class ReplayControl(BaseModel):
    action: str | None = None   # play | pause | reset
    speed: float | None = None


class SettingsIn(BaseModel):
    dry_run: bool | None = None
    mode: str | None = None
    push_url: str | None = None


# --------------------------------------------------------------- helpers
def _latest_reading(room_id):
    return db.one("SELECT * FROM readings WHERE room_id=? ORDER BY id DESC LIMIT 1", (room_id,))


def _recent_readings(per_room=5):
    out = []
    for rid in ROOMS:
        rows = db.q("SELECT * FROM readings WHERE room_id=? ORDER BY id DESC LIMIT ?", (rid, per_room))
        out.extend(reversed(rows))
    return out


def _running_hours(room_id: int) -> dict:
    """Compute real on-hours and idle-on-hours per device from recorded readings."""
    rows = db.q(
        "SELECT motion, light_on, fan_on, ac_on, received_at FROM readings WHERE room_id=? ORDER BY id ASC",
        (room_id,),
    )
    total_sec = {d: 0.0 for d in DEVICES}
    idle_sec = {d: 0.0 for d in DEVICES}
    if rows:
        max_gap = max(_max_reading_age(), 30)
        ts_list = [_parse_utc(r["received_at"]) for r in rows]
        for i in range(len(rows) - 1):
            dt = max(0.0, min((ts_list[i + 1] - ts_list[i]).total_seconds(), max_gap))
            for d in DEVICES:
                if rows[i][f"{d}_on"]:
                    total_sec[d] += dt
                    if not rows[i]["motion"]:
                        idle_sec[d] += dt
        tail = max(0.0, (datetime.now(timezone.utc) - ts_list[-1]).total_seconds())
        if tail <= max_gap:
            for d in DEVICES:
                if rows[-1][f"{d}_on"]:
                    total_sec[d] += tail
                    if not rows[-1]["motion"]:
                        idle_sec[d] += tail
    return {
        "total": {d: round(total_sec[d] / 3600, 3) for d in DEVICES},
        "idle": {d: round(idle_sec[d] / 3600, 3) for d in DEVICES},
    }


def _smart_suggestions() -> list[dict]:
    """Derive pattern-based suggestions from SQLite history and timetable (no invented numbers)."""
    suggestions = []
    # 1. Rooms/devices repeatedly left on
    repeats = db.q(
        """SELECT room_id, device, COUNT(*) n
           FROM alerts GROUP BY room_id, device HAVING n >= 2 ORDER BY n DESC"""
    )
    for row in repeats:
        rid, dev, n = row["room_id"], row["device"], row["n"]
        name = ROOMS.get(rid, {}).get("name", f"Room {rid}")
        classes = context.today_classes(rid)
        last_end = classes[-1]["end"] if classes else None
        action_hint = (
            f"Consider an end-of-class check around {last_end}."
            if last_end
            else "Consider posting an occupancy shutoff reminder."
        )
        suggestions.append({
            "type": "repeat_wastage",
            "room_id": rid,
            "room_name": name,
            "device": dev,
            "count": n,
            "message": f"{name} {dev.upper()} was left on {n} times when empty.",
            "suggestion": action_hint,
        })

    # 2. Rooms currently empty with equipment still on right after a scheduled class
    for rid, meta in ROOMS.items():
        after = context.after_class_info(rid)
        latest = _latest_reading(rid)
        if not after or not latest or latest["motion"]:
            continue
        on_devs = [d.upper() for d in DEVICES if latest[f"{d}_on"]]
        if on_devs:
            suggestions.append({
                "type": "after_class",
                "room_id": rid,
                "room_name": meta["name"],
                "device": on_devs[0].lower(),
                "count": len(on_devs),
                "message": (
                    f"{meta['name']} still has {', '.join(on_devs)} ON "
                    f"{after['minutes_ago']} min after {after['subject']} ended at {after['end']}."
                ),
                "suggestion": "Approve pending recommendations or turn off idle devices after class.",
            })
    return suggestions


def _house_keeping(reading: dict):
    """After each reading: confirm savings, resolve alerts, raise new alerts + advice."""
    rid = reading["room_id"]
    # 1. a new reading confirms a switched-off device -> record savings
    for s in db.q("SELECT * FROM savings WHERE room_id=? AND status='pending'", (rid,)):
        if not reading[f"{s['device']}_on"]:
            db.ex("UPDATE savings SET status='confirmed', confirmed_at=? WHERE id=?", (db.now(), s["id"]))
    # 2. resolve open alerts whose cause is gone (device off, or somebody came in)
    for a in db.q("SELECT * FROM alerts WHERE room_id=? AND status='open'", (rid,)):
        if reading["motion"] or not reading[f"{a['device']}_on"]:
            db.ex("UPDATE alerts SET status='resolved', resolved_at=? WHERE id=?", (db.now(), a["id"]))
            db.ex("UPDATE recommendations SET status='expired' WHERE alert_id=? AND status='pending'", (a["id"],))
    # 3. new alerts from ML wastage detector
    for alert in ig.detect_wastage(_recent_readings()):
        if alert["room_id"] != rid:
            continue
        if db.one("SELECT id FROM alerts WHERE room_id=? AND device=? AND status='open'",
                  (alert["room_id"], alert["device"])):
            continue
        # protect classes: stay quiet if one is running or about to start
        busy, free_hours, note = context.room_schedule(alert["room_id"])
        if busy:
            continue
        after = context.after_class_info(alert["room_id"])
        atype = alert.get("type", "wastage")
        if after and atype in ("wastage", "empty_room_device_on"):
            atype = "left_on_after_class"
        aid = db.ex(
            "INSERT INTO alerts(room_id,device,type,message,status,created_at) VALUES(?,?,?,?,?,?)",
            (alert["room_id"], alert["device"], atype, alert["message"], "open", db.now()),
        )
        outside = context.outside_temp()
        rec = ig.recommend({**alert, "id": aid, "free_hours": free_hours, "outside_c": outside})
        extra = f" Timetable: {note}. Outside: {outside} C."
        if after:
            extra += f" Left on {after['minutes_ago']} min after {after['subject']} ended ({after['end']})."
        repeat_n = db.one("SELECT COUNT(*) n FROM alerts WHERE room_id=? AND device=?",
                          (alert["room_id"], alert["device"]))["n"]
        if repeat_n >= 2:
            rname = ROOMS.get(alert["room_id"], {}).get("name", f"Room {alert['room_id']}")
            extra += f" Repeat pattern: {rname} {alert['device']} left on {repeat_n} times."
        if alert["device"] == "ac" and outside is not None and outside <= 24:
            extra += " Mild weather, so a fan is enough if people return."
        elif alert["device"] == "ac" and outside is not None and outside >= 27:
            extra += f" Warm outside ({outside} C), so idle AC wastes extra power."
        rec["reason"] += extra
        db.ex(
            """INSERT INTO recommendations(alert_id,room_id,device,action,kwh,rupees,co2,reason,status,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (aid, alert["room_id"], alert["device"], rec["action"], rec["kwh"], rec["rupees"],
             rec["co2"], rec["reason"], "pending", db.now()),
        )


def _parse_utc(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _max_reading_age() -> int:
    return int(os.environ.get("SC_MAX_READING_AGE", MAX_READING_AGE_SECONDS))


def _command_ttl() -> int:
    return int(os.environ.get("SC_COMMAND_TTL", COMMAND_TTL_SECONDS))


def _reading_age_seconds(reading: dict) -> float:
    ts = reading.get("received_at") or reading.get("timestamp")
    return (datetime.now(timezone.utc) - _parse_utc(ts)).total_seconds()


def _expire_old_commands():
    """Expire queued commands (and their pending savings) once they exceed COMMAND_TTL_SECONDS."""
    ttl = _command_ttl()
    now_dt = datetime.now(timezone.utc)
    for c in db.q("SELECT id, recommendation_id, created_at FROM commands WHERE status='queued'"):
        if (now_dt - _parse_utc(c["created_at"])).total_seconds() > ttl:
            db.ex("UPDATE commands SET status='expired', detail='command expired before delivery' WHERE id=?", (c["id"],))
            if c["recommendation_id"]:
                db.ex("UPDATE savings SET status='expired' WHERE recommendation_id=? AND status='pending'",
                      (c["recommendation_id"],))


def _log_command(room_id, device, action, status, who, rec_id, detail="", device_id=None, ack_status=None):
    return db.ex(
        """INSERT INTO commands(room_id,device,action,device_id,ack_status,status,approved_by,recommendation_id,detail,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (room_id, device, action, device_id, ack_status, status, who, rec_id, detail, db.now()),
    )


def require_admin(x_admin_key: str = Header(default="")):
    """Protects admin actions when the ADMIN_KEY environment variable is set."""
    key = os.environ.get("ADMIN_KEY", "")
    if key and not secrets.compare_digest(x_admin_key.encode(), key.encode()):
        raise HTTPException(401, "Admin key required")


def require_device(x_device_key: str = Header(default="")):
    """Protects device endpoints when the DEVICE_KEY environment variable is set."""
    key = os.environ.get("DEVICE_KEY", "")
    if key and not secrets.compare_digest(x_device_key.encode(), key.encode()):
        raise HTTPException(401, "Device key required")


ADMIN = [Depends(require_admin)]
DEVICE = [Depends(require_device)]


async def _read_json_request(request: Request) -> dict:
    raw = await request.body()
    if not raw:
        raise HTTPException(422, "Empty request body")
    try:
        parsed = json.loads(raw.decode("utf-8"))
        if isinstance(parsed, str):
            parsed = json.loads(parsed)
    except Exception as exc:
        raise HTTPException(422, f"Invalid JSON body: {exc}") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(422, "JSON body must be an object")
    return parsed


# --------------------------------------------------------------- endpoints
@app.post("/reading", dependencies=DEVICE)
async def post_reading(request: Request):
    data = await _read_json_request(request)
    return _handle_reading(Reading.model_validate(data))


def _handle_reading(r: Reading):
    rid = resolve_room_id(r.room_id)
    if rid is None:
        raise HTTPException(400, f"Unknown room_id {r.room_id}")
    if not math.isfinite(r.temperature):
        raise HTTPException(400, "Invalid temperature")
    row = r.model_dump()
    row["room_id"] = rid
    row["timestamp"] = row["timestamp"] or db.now()
    occ_count = row.get("occupancy_count")
    if occ_count is None:
        occ_count = 1 if r.motion else 0
    row["occupancy_count"] = max(0, int(occ_count))
    for k in ("motion", "light_on", "fan_on", "ac_on"):
        row[k] = int(row[k])
    db.ex(
        """INSERT INTO readings(room_id,timestamp,temperature,motion,light_on,fan_on,ac_on,occupancy_count,received_at)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (row["room_id"], row["timestamp"], row["temperature"], row["motion"], row["light_on"],
         row["fan_on"], row["ac_on"], row["occupancy_count"], db.now()),
    )
    _last_seen["reading"] = datetime.now(timezone.utc)
    try:
        _house_keeping(row)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))
    return {"ok": True, "room_id": rid, "room_code": room_code(rid)}


@app.post("/", dependencies=DEVICE)
def post_legacy_reading(payload: dict | str):
    """Compatibility endpoint for SBC scripts that still post to the server root.

    Legacy Classroom payload:
    {"classroom":"A","motion":1,"temperature":350,"occupied":1}
    """
    if isinstance(payload, str):
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise HTTPException(400, "Legacy payload must be valid JSON") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(400, "Legacy payload must contain a JSON object")
        payload = parsed

    classroom = str(payload.get("classroom") or "").strip().upper()
    classroom_rooms = {"A": 3, "B": 4}
    room_id = payload.get("room_id")
    if room_id is None:
        room_id = classroom_rooms.get(classroom)
    if room_id not in ROOMS:
        raise HTTPException(400, "Legacy payload requires room_id or classroom A/B")

    raw_temperature = payload.get("temperature")
    if raw_temperature is None:
        raise HTTPException(400, "Legacy payload requires temperature")
    raw_temperature = float(raw_temperature)
    if not math.isfinite(raw_temperature):
        raise HTTPException(400, "Invalid temperature")

    if "occupied" in payload or raw_temperature > 100:
        temperature = round(max(0.0, min(50.0, raw_temperature * 50.0 / 1023.0)), 1)
        raw_is_temperature_sensor_value = True
    else:
        temperature = raw_temperature
        raw_is_temperature_sensor_value = False

    occupied = bool(payload.get("occupied", payload.get("motion", 0)))

    light_on = payload.get("light_on")
    fan_on = payload.get("fan_on")
    ac_on = payload.get("ac_on")
    if light_on is None:
        light_on = occupied
    if fan_on is None:
        fan_on = occupied
    if ac_on is None:
        ac_on = occupied and (
            raw_temperature > 350 if raw_is_temperature_sensor_value else temperature >= 26.0
        )

    row = {
        "room_id": int(room_id),
        "timestamp": db.now(),
        "temperature": temperature,
        "motion": int(occupied),
        "light_on": int(bool(light_on)),
        "fan_on": int(bool(fan_on)),
        "ac_on": int(bool(ac_on)),
    }
    db.ex(
        """INSERT INTO readings(room_id,timestamp,temperature,motion,light_on,fan_on,ac_on,received_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (row["room_id"], row["timestamp"], row["temperature"], row["motion"],
         row["light_on"], row["fan_on"], row["ac_on"], db.now()),
    )
    _last_seen["reading"] = datetime.now(timezone.utc)
    _house_keeping(row)
    return {"ok": True, "room_id": row["room_id"], "temperature_c": temperature}


@app.post("/packet-tracer/reading", dependencies=DEVICE)
async def post_packet_tracer_reading(request: Request):
    r = PacketTracerReading.model_validate(await _read_json_request(request))
    room_id = resolve_room_id(r.classroom)
    if room_id is None:
        raise HTTPException(400, f"Unknown classroom {r.classroom}")
    temperature_c = round((r.temperature - 261) / 15.64, 1)
    _handle_reading(Reading(
        room_id=room_id,
        temperature=temperature_c,
        motion=r.occupied,
        light_on=r.light_on,
        fan_on=r.fan_on,
        ac_on=r.ac_on,
        occupancy_count=r.occupancy_count if r.occupancy_count is not None else (1 if r.occupied else 0),
    ))

    command = command_next(room=room_id)["command"]
    if command is None:
        return PlainTextResponse("OK")

    token = {
        ("light", "off"): "LIGHT_OFF",
        ("light", "on"): "LIGHT_ON",
        ("light", "auto"): "LIGHT_AUTO",
        ("fan", "off"): "FAN_OFF",
        ("fan", "on"): "FAN_ON",
        ("fan", "auto"): "FAN_AUTO",
        ("ac", "off"): "AC_OFF",
        ("ac", "on"): "AC_ON",
        ("ac", "auto"): "AC_AUTO",
    }[(command["device"], command["action"])]
    return PlainTextResponse(token)


@app.get("/rooms")
def get_rooms():
    out = []
    for rid, meta in ROOMS.items():
        r = _latest_reading(rid)
        busy, free_hours, note = context.room_schedule(rid)
        after = context.after_class_info(rid)
        hrs = _running_hours(rid)
        wastage_count = db.one("SELECT COUNT(*) n FROM alerts WHERE room_id=?", (rid,))["n"]
        item = {
            "room_id": rid, "room_code": room_code(rid), "name": meta["name"], "type": meta["type"],
            "has_data": r is not None,
            "schedule": {"busy": busy, "free_hours": free_hours, "note": note, "after_class": after},
            "running_hours": hrs["total"],
            "idle_hours": hrs["idle"],
            "wastage_count": wastage_count,
        }
        if r:
            try:
                kw_now = ig.room_power(r)
            except RuntimeError as exc:
                raise HTTPException(503, str(exc))
            item.update({
                "temperature": r["temperature"], "motion": bool(r["motion"]),
                "occupancy_count": r.get("occupancy_count") if r.get("occupancy_count") is not None else (1 if r["motion"] else 0),
                "light_on": bool(r["light_on"]), "fan_on": bool(r["fan_on"]), "ac_on": bool(r["ac_on"]),
                "kw_now": kw_now, "timestamp": r["timestamp"],
            })
        out.append(item)
    return out


@app.get("/insights")
def get_insights():
    """Campus-wide occupancy, weather, timetable, equipment running hours, and smart pattern suggestions."""
    occ = empty = no_data = 0
    total_hrs = {d: 0.0 for d in DEVICES}
    idle_hrs = {d: 0.0 for d in DEVICES}
    for rid in ROOMS:
        r = _latest_reading(rid)
        if r is None:
            no_data += 1
        elif r["motion"]:
            occ += 1
        else:
            empty += 1
        hrs = _running_hours(rid)
        for d in DEVICES:
            total_hrs[d] = round(total_hrs[d] + hrs["total"][d], 3)
            idle_hrs[d] = round(idle_hrs[d] + hrs["idle"][d], 3)

    classes = [
        {**c, "room_name": ROOMS.get(c["room_id"], {}).get("name", str(c["room_id"]))}
        for c in context.today_classes()
    ]
    return {
        "weather": {
            "outside_c": context.outside_temp(),
            "source": "live" if os.environ.get("SC_WEATHER_URL") else "unconfigured",
            "time_label": context.now().strftime("%a %H:%M"),
        },
        "occupancy": {"occupied": occ, "empty": empty, "no_data": no_data, "total": len(ROOMS)},
        "equipment_hours": {"total": total_hrs, "idle": idle_hrs},
        "timetable_today": classes,
        "smart_suggestions": _smart_suggestions(),
        "rates": {
            "device_kw": DEVICE_KW,
            "tariff_rs_per_kwh": TARIFF_RS_PER_KWH,
            "co2_kg_per_kwh": CO2_KG_PER_KWH,
        },
    }


@app.get("/status")
def get_status():
    online = _pt_online()
    return {
        "source": "live" if online else "replay",
        "source_label": "Live (Packet Tracer)" if online else "I-BLEND Historical",
        "pt_online": online,
        "dry_run": SETTINGS["dry_run"],
        "mode": SETTINGS["mode"],
        "admin_protected": bool(os.environ.get("ADMIN_KEY")),
        "device_protected": bool(os.environ.get("DEVICE_KEY")),
    }


@app.get("/forecast")
def get_forecast():
    w = replay.window()
    try:
        next_hours = ig.forecast("main", 6)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))
    return {
        "source": "replay",
        "timestamps": [p["timestamp"] for p in w],
        "actual": [p["actual"] for p in w],
        "forecast": [p["forecast"] for p in w],
        "next_hours": next_hours,
    }


@app.get("/alerts")
def get_alerts(status: str = "all"):
    sql = "SELECT * FROM alerts" + ("" if status == "all" else " WHERE status=?") + " ORDER BY id DESC LIMIT 100"
    return db.q(sql, () if status == "all" else (status,))


@app.get("/recommendations")
def get_recommendations():
    rows = db.q("SELECT * FROM recommendations ORDER BY (status='pending') DESC, rupees DESC, id DESC LIMIT 50")
    for r in rows:
        r["room_name"] = ROOMS.get(r["room_id"], {}).get("name", str(r["room_id"]))
        tags = []
        if "Left on" in (r.get("reason") or "") or context.after_class_info(r["room_id"]):
            tags.append("After class")
        n = db.one("SELECT COUNT(*) n FROM alerts WHERE room_id=? AND device=?",
                   (r["room_id"], r["device"]))["n"]
        if n >= 2:
            tags.append(f"Often left on ({n}x)")
        if "Mild weather" in (r.get("reason") or ""):
            tags.append("Mild weather")
        r["tags"] = tags
    return rows


@app.post("/approve", dependencies=ADMIN)
def approve(a: Approval):
    rec = db.one("SELECT * FROM recommendations WHERE id=?", (a.recommendation_id,))
    if not rec:
        raise HTTPException(404, "Recommendation not found")
    if rec["status"] != "pending":
        raise HTTPException(409, f"Recommendation is already {rec['status']}")
    if rec["device"] not in DEVICES:
        raise HTTPException(400, "Unknown device")
    # SAFETY: never switch anything off in a room that shows motion or has missing/old readings
    latest = _latest_reading(rec["room_id"])
    if latest is None:
        _log_command(rec["room_id"], rec["device"], rec["action"], "refused", a.approved_by, rec["id"],
                     "no reading for room")
        raise HTTPException(409, "Refused: no live reading for room")
    if latest["motion"]:
        _log_command(rec["room_id"], rec["device"], rec["action"], "refused", a.approved_by, rec["id"],
                     "motion detected")
        raise HTTPException(409, "Refused: the room shows motion")
    age = _reading_age_seconds(latest)
    max_age = _max_reading_age()
    if age > max_age:
        _log_command(rec["room_id"], rec["device"], rec["action"], "refused", a.approved_by, rec["id"],
                     f"reading too old ({int(age)}s > {max_age}s)")
        raise HTTPException(409, f"Refused: latest reading is too old ({int(age)}s > {max_age}s)")

    db.ex("UPDATE recommendations SET status='approved', decided_at=?, decided_by=? WHERE id=?",
          (db.now(), a.approved_by, rec["id"]))
    db.ex("""INSERT INTO savings(recommendation_id,room_id,device,kwh,rupees,co2,status,created_at)
             VALUES(?,?,?,?,?,?,?,?)""",
          (rec["id"], rec["room_id"], rec["device"], rec["kwh"], rec["rupees"], rec["co2"], "pending", db.now()))

    cmd = {"room_id": rec["room_id"], "device": rec["device"], "action": rec["action"]}
    if SETTINGS["dry_run"]:
        status, detail = "dry_run", "dry run: nothing sent"
    elif SETTINGS["mode"] == "push" and SETTINGS["push_url"]:
        try:
            dkey = os.environ.get("DEVICE_KEY", "")
            hdrs = {"X-Device-Key": dkey} if dkey else {}
            requests.post(SETTINGS["push_url"], json=cmd, headers=hdrs, timeout=3).raise_for_status()
            status, detail = "sent", "pushed to board"
        except Exception as e:
            status, detail = "queued", f"push failed ({e.__class__.__name__}); queued for polling"
    else:
        status, detail = "queued", "waiting for the board to poll /command/next"
    cid = _log_command(cmd["room_id"], cmd["device"], cmd["action"], status, a.approved_by, rec["id"], detail)
    return {"ok": True, "command_id": cid, "command": cmd, "status": status, "detail": detail}


@app.post("/reject", dependencies=ADMIN)
def reject(r: Rejection):
    rec = db.one("SELECT * FROM recommendations WHERE id=?", (r.recommendation_id,))
    if not rec:
        raise HTTPException(404, "Recommendation not found")
    if rec["status"] != "pending":
        raise HTTPException(409, f"Recommendation is already {rec['status']}")
    db.ex("UPDATE recommendations SET status='rejected', decided_at=?, decided_by=? WHERE id=?",
          (db.now(), r.rejected_by, rec["id"]))
    return {"ok": True}


@app.post("/command", dependencies=ADMIN)
def post_device_command(cmd_in: DeviceCommandIn):
    """Direct two-way control command for any room/device (ON, OFF, AUTO)."""
    rid = resolve_room_id(cmd_in.room_id)
    if rid is None:
        raise HTTPException(400, f"Unknown room_id {cmd_in.room_id}")

    dev = (cmd_in.device_type or cmd_in.device or "").strip().lower()
    if dev not in DEVICES:
        raise HTTPException(400, f"Unknown device_type {dev!r}; expected one of {DEVICES}")

    act = (cmd_in.command or cmd_in.action or "").strip().lower()
    if act not in ("on", "off", "auto"):
        raise HTTPException(400, f"Invalid command {act!r}; expected ON, OFF, or AUTO")

    rcode = room_code(rid)
    dev_id = (cmd_in.device_id or f"{dev.upper()}_{rcode}").strip()

    _expire_old_commands()
    existing = db.one(
        "SELECT * FROM commands WHERE room_id=? AND device=? AND action=? AND status='queued' ORDER BY id DESC LIMIT 1",
        (rid, dev, act),
    )
    if existing:
        return {
            "ok": True,
            "deduplicated": True,
            "command_id": existing["id"],
            "command": {
                "room_id": rid,
                "room_code": rcode,
                "device_id": existing["device_id"] or dev_id,
                "device_type": dev,
                "command": act.upper(),
            },
            "status": "queued",
            "detail": "identical command already queued",
        }

    status = "dry_run" if SETTINGS["dry_run"] else "queued"
    detail = "dry run: nothing sent" if SETTINGS["dry_run"] else "waiting for the board to poll /command/next"
    cid = _log_command(rid, dev, act, status, cmd_in.requested_by, None, detail, device_id=dev_id)
    return {
        "ok": True,
        "deduplicated": False,
        "command_id": cid,
        "command": {
            "room_id": rid,
            "room_code": rcode,
            "device_id": dev_id,
            "device_type": dev,
            "command": act.upper(),
        },
        "status": status,
        "detail": detail,
    }


@app.post("/command/ack", dependencies=DEVICE)
async def post_command_ack(request: Request):
    """Confirmation from Packet Tracer SBC after executing a command."""
    ack = CommandAckIn.model_validate(await _read_json_request(request))
    c = db.one("SELECT * FROM commands WHERE id=?", (ack.command_id,))
    if not c:
        raise HTTPException(404, f"Command {ack.command_id} not found")
    detail = ack.detail or c["detail"] or ""
    db.ex(
        "UPDATE commands SET ack_status=?, detail=? WHERE id=?",
        (ack.status, detail, ack.command_id),
    )
    return {"ok": True, "command_id": ack.command_id, "ack_status": ack.status}


@app.get("/command/next", dependencies=DEVICE)
def command_next(room: int | str = Query(...)):
    """Polling delivery: re-checks expiry, freshness, and motion (for auto-off recs) before handing out a command."""
    rid = resolve_room_id(room)
    if rid is None:
        raise HTTPException(400, f"Unknown room {room}")
    _last_seen["poll"] = datetime.now(timezone.utc)
    _expire_old_commands()

    c = db.one("SELECT * FROM commands WHERE room_id=? AND status='queued' ORDER BY id LIMIT 1", (rid,))
    if not c:
        return {"command": None}

    latest = _latest_reading(rid)
    max_age = _max_reading_age()
    refuse_reason = None
    if c["recommendation_id"] is not None:
        if latest is None:
            refuse_reason = "no reading on collection"
        elif _reading_age_seconds(latest) > max_age:
            refuse_reason = f"reading too old on collection (>{max_age}s)"
        elif c["action"] == "off" and latest["motion"]:
            refuse_reason = "motion detected on collection"

    if refuse_reason:
        db.ex("UPDATE commands SET status='refused', detail=? WHERE id=?", (refuse_reason, c["id"]))
        if c["recommendation_id"]:
            db.ex("UPDATE savings SET status='expired' WHERE recommendation_id=? AND status='pending'",
                  (c["recommendation_id"],))
        return {"command": None}

    db.ex("UPDATE commands SET status='sent', detail='delivered by polling' WHERE id=?", (c["id"],))
    rcode = room_code(rid)
    return {
        "command": {"id": c["id"], "room_id": c["room_id"], "device": c["device"], "action": c["action"]},
        "meta": {
            "room_code": rcode,
            "device_id": c["device_id"] or f"{c['device'].upper()}_{rcode}",
            "device_type": c["device"],
            "command": c["action"].upper(),
            "timestamp": c["created_at"],
        },
    }


@app.get("/commands")
def get_commands():
    """Audit log: every command with time, room and who approved it."""
    _expire_old_commands()
    return db.q("SELECT * FROM commands ORDER BY id DESC LIMIT 100")


@app.post("/whatif")
def post_whatif(s: Scenario):
    try:
        return ig.what_if(s.model_dump())
    except RuntimeError as exc:
        raise HTTPException(503, str(exc))


@app.get("/savings")
def get_savings():
    _expire_old_commands()
    rows = db.q("SELECT * FROM savings WHERE status='confirmed' ORDER BY confirmed_at, id")
    cum, run = [], 0.0
    for r in rows:
        run += r["rupees"]
        cum.append({"t": r["confirmed_at"], "rupees": round(run, 2)})
    pending = db.one("SELECT COUNT(*) n FROM savings WHERE status='pending'")["n"]
    bva = replay.totals()
    base_kwh = bva["baseline_kwh"]
    act_kwh = bva["actual_kwh"]
    diff_kwh = round(base_kwh - act_kwh, 2)
    pct = round((diff_kwh / base_kwh) * 100, 1) if base_kwh > 0 else 0.0
    return {
        "confirmed_actions": len(rows),
        "pending_actions": pending,
        "kwh": round(sum(r["kwh"] for r in rows), 3),
        "rupees": round(sum(r["rupees"] for r in rows), 2),
        "co2": round(sum(r["co2"] for r in rows), 3),
        "cumulative": cum,
        "baseline_vs_actual": bva,
        "before_after": {
            "before": {
                "kwh": base_kwh,
                "rupees": round(base_kwh * TARIFF_RS_PER_KWH, 2),
                "co2": round(base_kwh * CO2_KG_PER_KWH, 2),
            },
            "after": {
                "kwh": act_kwh,
                "rupees": round(act_kwh * TARIFF_RS_PER_KWH, 2),
                "co2": round(act_kwh * CO2_KG_PER_KWH, 2),
            },
            "saved_kwh": diff_kwh,
            "saved_rupees": round(diff_kwh * TARIFF_RS_PER_KWH, 2),
            "saved_co2": round(diff_kwh * CO2_KG_PER_KWH, 2),
            "reduction_pct": pct,
        },
    }


@app.get("/report/esg")
def get_esg_report():
    """Structured ESG sustainability summary for the dashboard report & print view."""
    sav = get_savings()
    ba = sav["before_after"]
    cmd_counts = {
        row["status"]: row["n"]
        for row in db.q("SELECT status, COUNT(*) n FROM commands GROUP BY status")
    }
    confirmed_rows = db.q(
        """SELECT room_id, device, kwh, rupees, co2, confirmed_at
           FROM savings WHERE status='confirmed' ORDER BY id DESC LIMIT 50"""
    )
    for r in confirmed_rows:
        r["room_name"] = ROOMS.get(r["room_id"], {}).get("name", str(r["room_id"]))
    return {
        "generated_at": db.now(),
        "campus": "D-Block Smart Campus",
        "source": "live" if _pt_online() else "replay",
        "confirmed": {
            "actions": sav["confirmed_actions"],
            "pending_actions": sav["pending_actions"],
            "kwh": sav["kwh"],
            "rupees": sav["rupees"],
            "co2": sav["co2"],
            "trees_equivalent_per_year": round(sav["co2"] / 21.0, 2),
        },
        "before_after": {
            **ba,
            "trees_equivalent_per_year": round(max(0.0, ba["saved_co2"]) / 21.0, 2),
        },
        "audit_summary": cmd_counts,
        "confirmed_history": confirmed_rows,
    }


@app.get("/report/esg.csv")
def export_esg_csv():
    """Downloadable CSV ESG sustainability & audit report."""
    rep = get_esg_report()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Smart Campus ESG Sustainability Report", rep["generated_at"]])
    w.writerow([])
    w.writerow(["Section", "Metric", "Value", "Unit / Note"])
    w.writerow(["Live Confirmed", "Actions Confirmed", rep["confirmed"]["actions"], "actions"])
    w.writerow(["Live Confirmed", "Energy Saved", rep["confirmed"]["kwh"], "kWh"])
    w.writerow(["Live Confirmed", "Cost Saved", rep["confirmed"]["rupees"], "INR"])
    w.writerow(["Live Confirmed", "CO2 Avoided", rep["confirmed"]["co2"], "kg CO2"])
    w.writerow(["Live Confirmed", "Trees Equivalent (est. 21 kg CO2/tree/yr)", rep["confirmed"]["trees_equivalent_per_year"], "trees/yr"])
    ba = rep["before_after"]
    w.writerow(["Replay Before/After", "Before (Baseline)", ba["before"]["kwh"], "kWh"])
    w.writerow(["Replay Before/After", "After (Smart Campus)", ba["after"]["kwh"], "kWh"])
    w.writerow(["Replay Before/After", "Energy Reduction", ba["saved_kwh"], f"{ba['reduction_pct']}%"])
    w.writerow(["Replay Before/After", "CO2 Avoided (Replay)", ba["saved_co2"], "kg CO2"])
    w.writerow([])
    w.writerow(["Confirmed Actions History", "Room", "Device", "kWh", "INR", "kg CO2", "Confirmed At"])
    for r in rep["confirmed_history"]:
        w.writerow(["", r["room_name"], r["device"], r["kwh"], r["rupees"], r["co2"], r["confirmed_at"]])
    w.writerow([])
    w.writerow(["Command Audit Log", "Room", "Device", "Action", "Status", "Approved By", "Detail", "Created At"])
    for c_row in db.q("SELECT * FROM commands ORDER BY id DESC LIMIT 100"):
        rname = ROOMS.get(c_row["room_id"], {}).get("name", str(c_row["room_id"]))
        w.writerow(["", rname, c_row["device"], c_row["action"], c_row["status"], c_row["approved_by"], c_row["detail"], c_row["created_at"]])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="smart-campus-esg-report.csv"'},
    )


@app.get("/replay")
def get_replay():
    return replay.snapshot()


@app.post("/replay/control", dependencies=ADMIN)
def replay_control(c: ReplayControl):
    return replay.control(c.action, c.speed)


@app.post("/chat")
def post_chat(c: ChatIn):
    return chatbot.answer(c.message, session_id=c.session_id or "default", history=c.history)


@app.get("/chat/suggestions")
def chat_suggestions():
    return chatbot.SUGGESTIONS


@app.get("/settings", dependencies=ADMIN)
def get_settings():
    return SETTINGS


@app.post("/settings", dependencies=ADMIN)
def post_settings(s: SettingsIn):
    if s.dry_run is not None:
        SETTINGS["dry_run"] = s.dry_run
    if s.mode in ("push", "polling"):
        SETTINGS["mode"] = s.mode
    if s.push_url is not None:
        if s.push_url and not s.push_url.startswith(("http://", "https://")):
            raise HTTPException(400, "push_url must start with http:// or https://")
        SETTINGS["push_url"] = s.push_url
    return SETTINGS


@app.get("/integrations")
def get_integrations():
    """Which teammate integrations are real or unavailable."""
    return ig.STATUS


@app.get("/integrations/details")
def get_integrations_details():
    """Detailed status including validation/runtime errors."""
    return ig.DETAILS


_ML_SUMMARY_CACHE = None


@app.post("/api/ml/analyze")
def ml_analyze(payload: dict):
    """Person 3 Stage 8B endpoint: building-level forecast, wastage detection, and advice."""
    if not ig.ml_loaded():
        raise HTTPException(503, "Person 3 ML artifacts are not loaded")
    try:
        return ig.analyze_building_ml(payload)
    except (ValueError, KeyError) as exc:
        raise HTTPException(400, detail=str(exc))


@app.get("/api/ml/summary")
def ml_summary():
    """Cached Person 3 Stage 8A/8B/8C metrics, I-BLEND vs XGBoost trace, and top advice."""
    global _ML_SUMMARY_CACHE
    if not ig.ml_loaded():
        return {"available": False, "reason": "Person 3 ML artifacts not loaded"}
    if _ML_SUMMARY_CACHE is not None:
        return _ML_SUMMARY_CACHE

    out_dir = ig.ml_outputs_dir()
    metrics, improvements, series = [], [], []
    m_path = out_dir / "stage8c_forecasting_metrics.csv"
    if m_path.exists():
        with open(m_path, newline="", encoding="utf-8") as f:
            metrics = list(csv.DictReader(f))
    b_path = out_dir / "stage8c_baseline_improvement.csv"
    if b_path.exists():
        with open(b_path, newline="", encoding="utf-8") as f:
            improvements = list(csv.DictReader(f))
    f_path = out_dir / "forecast_results.csv"
    if f_path.exists():
        with open(f_path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        for r in rows[:72]:
            series.append({
                "timestamp": r["timestamp"],
                "actual": round(float(r["actual_kwh"]), 2),
                "xgb": round(float(r["xgb_pred"]), 2),
                "baseline": round(float(r["pred_prev_week"]), 2),
            })

    analysis = ig.analyze_building_ml(ig.default_ml_payload("historical_replay", "D-Block (I-BLEND)"))
    _ML_SUMMARY_CACHE = {
        "available": True,
        "model_training_building": analysis["model_training_building"],
        "forecast": analysis["forecast"],
        "estimated_excess_kwh_not_verified_savings": analysis["estimated_excess_kwh_not_verified_savings"],
        "administrator_approval_required": analysis["administrator_approval_required"],
        "metrics": metrics,
        "improvements": improvements,
        "series": series,
        "events_count": len(analysis["events"]),
        "recommendations": analysis["recommendations"][:6],
    }
    return _ML_SUMMARY_CACHE


@app.get("/api/energy/campus")
def energy_campus():
    """Person 4 energy_from_readings across recorded Packet Tracer readings."""
    from energy.calculator import energy_from_readings
    rows = db.q("SELECT * FROM readings ORDER BY id ASC LIMIT 2000")
    return energy_from_readings(rows)


@app.get("/api/energy/optimize")
def energy_optimize(day: str = Query(default="Mon")):
    """Person 4 schedule optimizer: spread heavy lab loads and merge small classes."""
    from energy.optimizer import optimize_schedule
    return optimize_schedule(day=day)


@app.post("/integrations/reload", dependencies=ADMIN)
def reload_integrations():
    """Re-import ml/api.py and energy/api.py without restarting the server."""
    global _ML_SUMMARY_CACHE
    _ML_SUMMARY_CACHE = None
    return ig.reload()


@app.post("/admin/reset", dependencies=ADMIN)
def admin_reset():
    """Wipe stored operational data."""
    db.reset()
    chatbot.reset_sessions()
    return {"ok": True}


# Serve the built dashboard if it exists (one-command start). API routes above win.
_dist = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="ui")
