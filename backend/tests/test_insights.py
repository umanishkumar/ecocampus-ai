"""Phase 5 tests: timetable, weather, occupancy, equipment running hours,
and smarter suggestions (after-class & repeat patterns).
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault("SC_DB", os.path.join(tempfile.mkdtemp(), "test_insights.db"))
os.environ.setdefault("SC_NOW", "2026-12-10T11:20:00")
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"
os.environ.pop("ADMIN_KEY", None)
os.environ.pop("DEVICE_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

import db  # noqa: E402
from main import app  # noqa: E402

c = TestClient(app)


def _post(room=2, motion=False, ac=True):
    return c.post(
        "/reading",
        json={"room_id": room, "temperature": 27.5, "motion": motion,
              "light_on": False, "fan_on": False, "ac_on": ac},
    )


def test_insights_and_after_class_suggestion(monkeypatch):
    # Thu 11:20 -> Java Lab in Room 2 (09:00-11:00) ended 20 min ago!
    monkeypatch.setenv("SC_NOW", "2026-12-10T11:20:00")
    c.post("/admin/reset")

    assert _post(room=1, motion=True, ac=True).status_code == 200
    for _ in range(3):
        assert _post(room=2, motion=False, ac=True).status_code == 200

    ins = c.get("/insights").json()
    assert ins["weather"]["outside_c"] is None
    assert ins["weather"]["source"] in ("live", "unconfigured")
    assert ins["occupancy"]["occupied"] == 1
    assert ins["occupancy"]["empty"] == 1
    assert ins["occupancy"]["no_data"] == 3
    assert len(ins["timetable_today"]) > 0
    assert ins["rates"]["tariff_rs_per_kwh"] > 0 and "ac" in ins["rates"]["device_kw"]

    # After-class smart suggestion + tag
    after_suggestions = [s for s in ins["smart_suggestions"] if s["type"] == "after_class"]
    assert any(s["room_id"] == 2 and "Java Lab" in s["message"] for s in after_suggestions)

    alerts = c.get("/alerts?status=open").json()
    assert alerts[0]["type"] == "left_on_after_class"

    recs = c.get("/recommendations").json()
    assert "After class" in recs[0]["tags"]
    assert "Java Lab" in recs[0]["reason"]


def test_equipment_running_hours_and_repeat_pattern(monkeypatch):
    monkeypatch.setenv("SC_NOW", "2026-12-10T17:00:00")
    c.post("/admin/reset")

    # First wastage event in Lab 2
    _post(room=2, motion=True, ac=True)
    for _ in range(3):
        _post(room=2, motion=False, ac=True)
    # Person returns (resolves alert 1), then leaves again -> second wastage event
    _post(room=2, motion=True, ac=True)
    for _ in range(3):
        _post(room=2, motion=False, ac=True)

    # Space out reading timestamps by 20s each (7 intervals * 20s = 140s)
    now = datetime.now(timezone.utc)
    rows = db.q("SELECT id FROM readings WHERE room_id=2 ORDER BY id ASC")
    for idx, r in enumerate(rows):
        ts = (now - timedelta(seconds=(len(rows) - idx) * 20)).isoformat(timespec="seconds")
        db.ex("UPDATE readings SET received_at=? WHERE id=?", (ts, r["id"]))

    rooms = {r["room_id"]: r for r in c.get("/rooms").json()}
    assert rooms[2]["running_hours"]["ac"] > 0
    assert rooms[2]["idle_hours"]["ac"] > 0
    assert rooms[2]["wastage_count"] >= 2

    ins = c.get("/insights").json()
    assert ins["equipment_hours"]["total"]["ac"] > 0
    repeats = [s for s in ins["smart_suggestions"] if s["type"] == "repeat_wastage"]
    assert repeats and repeats[0]["room_id"] == 2 and repeats[0]["count"] >= 2

    recs = c.get("/recommendations").json()
    pending = [r for r in recs if r["status"] == "pending"]
    assert any(t.startswith("Often left on") for t in pending[0]["tags"])
