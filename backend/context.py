"""Timetable and weather context inputs."""
import csv
import os
import math
from datetime import datetime

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
SOON_MINUTES = 15


def _rows(name):
    with open(os.path.join(_DATA, name), newline="") as f:
        return list(csv.DictReader(f))


def now() -> datetime:
    fixed = os.environ.get("SC_NOW")
    return datetime.fromisoformat(fixed) if fixed else datetime.now()


def _minutes(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def today_classes(room_id: int | None = None) -> list[dict]:
    """Return today's timetable rows (optionally filtered by room_id) with live status."""
    t = now()
    cur = t.hour * 60 + t.minute
    day = t.strftime("%a")
    rows = [
        r for r in _rows("timetable.csv")
        if r["day"] == day and (room_id is None or int(r["room_id"]) == room_id)
    ]
    rows.sort(key=lambda r: (r["start"], int(r["room_id"])))
    out = []
    for r in rows:
        start, end = _minutes(r["start"]), _minutes(r["end"])
        if start <= cur < end:
            status = "running"
        elif start - SOON_MINUTES <= cur < start:
            status = "starting_soon"
        elif cur < start:
            status = "upcoming"
        else:
            status = "ended"
        out.append({
            "room_id": int(r["room_id"]),
            "day": r["day"],
            "start": r["start"],
            "end": r["end"],
            "subject": r["subject"],
            "status": status,
        })
    return out


def after_class_info(room_id: int, window_minutes: int = 120) -> dict | None:
    """If no class is running/starting soon and one ended recently, return details."""
    t = now()
    cur = t.hour * 60 + t.minute
    classes = today_classes(room_id)
    if any(c["status"] in ("running", "starting_soon") for c in classes):
        return None
    ended = [c for c in classes if c["status"] == "ended"]
    if not ended:
        return None
    last = max(ended, key=lambda c: _minutes(c["end"]))
    mins_ago = cur - _minutes(last["end"])
    if 0 <= mins_ago <= window_minutes:
        return {"subject": last["subject"], "end": last["end"], "minutes_ago": mins_ago}
    return None


def room_schedule(room_id):
    """-> (busy, free_hours, note). busy = class running or starting soon."""
    t = now()
    cur = t.hour * 60 + t.minute
    today = sorted((r for r in _rows("timetable.csv")
                    if r["day"] == t.strftime("%a") and int(r["room_id"]) == room_id),
                   key=lambda r: r["start"])
    for r in today:
        start, end = _minutes(r["start"]), _minutes(r["end"])
        if start - SOON_MINUTES <= cur < end:
            return True, 0.0, f"{r['subject']} {r['start']}-{r['end']}"
        if start > cur:
            return False, round((start - cur) / 60, 2), f"next class {r['subject']} at {r['start']}"
    recent = after_class_info(room_id)
    if recent:
        return False, 24.0, f"{recent['subject']} ended at {recent['end']}"
    return False, 24.0, "no more classes today"


def outside_temp():
    """Return live outside temperature when configured; never fabricate a value."""
    url = os.environ.get("SC_WEATHER_URL")
    if not url:
        return None
    import requests
    try:
        response = requests.get(url, timeout=2)
        response.raise_for_status()
        payload = response.json()
        value = payload.get("outside_c")
        if isinstance(value, bool):
            return None
        value = float(value)
        return value if math.isfinite(value) else None
    except Exception as exc:
        print(f"[context] Live weather unavailable: {exc!r}")
        return None
