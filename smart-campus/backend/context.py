"""Timetable and weather inputs (SIMULATED sample CSVs in data/ - edit them freely).
Set SC_NOW=2026-12-28T17:30 to pretend it is another time (rehearsals, tests)."""
import csv
import os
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
    return False, 24.0, "no more classes today"


def outside_temp():
    hour = now().hour
    return next(float(r["outside_c"]) for r in _rows("weather.csv") if int(r["hour"]) == hour)
