"""Smart Campus (PS09) - Team D-Block - server that everything talks to.
Run:  uvicorn main:app --reload --host 0.0.0.0 --port 8000     then open /docs
"""
import os
import pathlib
import secrets
from datetime import datetime, timezone

import requests
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import chat as chatbot
import context
import db
import integrations as ig
import replay
from config import DEVICES, LIVE_TIMEOUT_SECONDS, ROOMS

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


# --------------------------------------------------------------- models
class Reading(BaseModel):
    room_id: int
    timestamp: str | None = None
    temperature: float
    motion: bool
    light_on: bool
    fan_on: bool
    ac_on: bool


class Approval(BaseModel):
    recommendation_id: int
    approved_by: str = "admin"


class Rejection(BaseModel):
    recommendation_id: int
    rejected_by: str = "admin"


class Scenario(BaseModel):
    target: str = "all"       # labs | classrooms | all
    off_hour: int = 17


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
    # 3. new alerts from Person 3's detector (or the fake)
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
        aid = db.ex(
            "INSERT INTO alerts(room_id,device,type,message,status,created_at) VALUES(?,?,?,?,?,?)",
            (alert["room_id"], alert["device"], alert.get("type", "wastage"), alert["message"], "open", db.now()),
        )
        outside = context.outside_temp()
        rec = ig.recommend({**alert, "id": aid, "free_hours": free_hours, "outside_c": outside})
        extra = f" Timetable: {note}. Outside: {outside} C."
        if alert["device"] == "ac" and outside <= 24:
            extra += " Mild weather, so a fan is enough if people return."
        rec["reason"] += extra
        db.ex(
            """INSERT INTO recommendations(alert_id,room_id,device,action,kwh,rupees,co2,reason,status,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (aid, alert["room_id"], alert["device"], rec["action"], rec["kwh"], rec["rupees"],
             rec["co2"], rec["reason"], "pending", db.now()),
        )


def _log_command(room_id, device, action, status, who, rec_id, detail=""):
    return db.ex(
        """INSERT INTO commands(room_id,device,action,status,approved_by,recommendation_id,detail,created_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (room_id, device, action, status, who, rec_id, detail, db.now()),
    )


def require_admin(x_admin_key: str = Header(default="")):
    """Protects admin actions when the ADMIN_KEY environment variable is set."""
    key = os.environ.get("ADMIN_KEY", "")
    if key and not secrets.compare_digest(x_admin_key.encode(), key.encode()):
        raise HTTPException(401, "Admin key required")


ADMIN = [Depends(require_admin)]


# --------------------------------------------------------------- endpoints
@app.post("/reading")
def post_reading(r: Reading):
    row = r.model_dump()
    row["timestamp"] = row["timestamp"] or db.now()
    for k in ("motion", "light_on", "fan_on", "ac_on"):
        row[k] = int(row[k])
    db.ex(
        """INSERT INTO readings(room_id,timestamp,temperature,motion,light_on,fan_on,ac_on,received_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (row["room_id"], row["timestamp"], row["temperature"], row["motion"], row["light_on"],
         row["fan_on"], row["ac_on"], db.now()),
    )
    _last_seen["reading"] = datetime.now(timezone.utc)
    _house_keeping(row)
    return {"ok": True}


@app.get("/rooms")
def get_rooms():
    out = []
    for rid, meta in ROOMS.items():
        r = _latest_reading(rid)
        item = {"room_id": rid, "name": meta["name"], "type": meta["type"], "has_data": r is not None}
        if r:
            item.update({
                "temperature": r["temperature"], "motion": bool(r["motion"]),
                "light_on": bool(r["light_on"]), "fan_on": bool(r["fan_on"]), "ac_on": bool(r["ac_on"]),
                "kw_now": ig.room_power(r), "timestamp": r["timestamp"],
            })
        out.append(item)
    return out


@app.get("/status")
def get_status():
    online = _pt_online()
    return {
        "source": "live" if online else "replay",
        "source_label": "Live (Packet Tracer)" if online else "Replay (Simulated)",
        "pt_online": online,
        "dry_run": SETTINGS["dry_run"],
        "mode": SETTINGS["mode"],
    }


@app.get("/forecast")
def get_forecast():
    w = replay.window()
    return {
        "source": "replay",
        "timestamps": [p["timestamp"] for p in w],
        "actual": [p["actual"] for p in w],
        "forecast": [p["forecast"] for p in w],
        "next_hours": ig.forecast("main", 6),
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
    # SAFETY: never switch anything off in a room that shows motion
    latest = _latest_reading(rec["room_id"])
    if latest is None or latest["motion"]:
        _log_command(rec["room_id"], rec["device"], rec["action"], "refused", a.approved_by, rec["id"],
                     "motion detected" if latest else "no reading for room")
        raise HTTPException(409, "Refused: the room shows motion (or has no live reading)")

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
            requests.post(SETTINGS["push_url"], json=cmd, timeout=3).raise_for_status()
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


@app.get("/command/next")
def command_next(room: int = Query(...)):
    """Polling delivery: the board asks every few seconds, we hand over one waiting command."""
    _last_seen["poll"] = datetime.now(timezone.utc)
    c = db.one("SELECT * FROM commands WHERE room_id=? AND status='queued' ORDER BY id LIMIT 1", (room,))
    if not c:
        return {"command": None}
    db.ex("UPDATE commands SET status='sent', detail='delivered by polling' WHERE id=?", (c["id"],))
    return {"command": {"id": c["id"], "room_id": c["room_id"], "device": c["device"], "action": c["action"]}}


@app.get("/commands")
def get_commands():
    """Audit log: every command with time, room and who approved it."""
    return db.q("SELECT * FROM commands ORDER BY id DESC LIMIT 100")


@app.post("/whatif")
def post_whatif(s: Scenario):
    return ig.what_if(s.model_dump())


@app.get("/savings")
def get_savings():
    rows = db.q("SELECT * FROM savings WHERE status='confirmed' ORDER BY confirmed_at, id")
    cum, run = [], 0.0
    for r in rows:
        run += r["rupees"]
        cum.append({"t": r["confirmed_at"], "rupees": round(run, 2)})
    pending = db.one("SELECT COUNT(*) n FROM savings WHERE status='pending'")["n"]
    return {
        "confirmed_actions": len(rows),
        "pending_actions": pending,
        "kwh": round(sum(r["kwh"] for r in rows), 3),
        "rupees": round(sum(r["rupees"] for r in rows), 2),
        "co2": round(sum(r["co2"] for r in rows), 3),
        "cumulative": cum,
        "baseline_vs_actual": replay.totals(),
    }


@app.get("/replay")
def get_replay():
    return replay.snapshot()


@app.post("/replay/control")
def replay_control(c: ReplayControl):
    return replay.control(c.action, c.speed)


@app.post("/chat")
def post_chat(c: ChatIn):
    return chatbot.answer(c.message, session_id=c.session_id or "default", history=c.history)


@app.get("/chat/suggestions")
def chat_suggestions():
    return chatbot.SUGGESTIONS


@app.get("/settings")
def get_settings():
    return SETTINGS


@app.post("/settings", dependencies=ADMIN)
def post_settings(s: SettingsIn):
    if s.dry_run is not None:
        SETTINGS["dry_run"] = s.dry_run
    if s.mode in ("push", "polling"):
        SETTINGS["mode"] = s.mode
    if s.push_url is not None:
        SETTINGS["push_url"] = s.push_url
    return SETTINGS


@app.get("/integrations")
def get_integrations():
    """Which teammate functions are real and which are still fake."""
    return ig.STATUS


@app.post("/admin/reset", dependencies=ADMIN)
def admin_reset():
    """Wipe live data between rehearsals."""
    db.reset()
    chatbot.reset_sessions()
    return {"ok": True}


# Serve the built dashboard if it exists (one-command start). API routes above win.
_dist = pathlib.Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="ui")
