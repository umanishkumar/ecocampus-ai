"""Phase 3 safety and security tests:
- Motion re-checked when a queued command is collected (/command/next)
- Approval refused on old readings
- Collection refused on old readings
- Old queued commands expire automatically
- Admin actions and device endpoints protected by X-Admin-Key / X-Device-Key
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

os.environ.setdefault("SC_DB", os.path.join(tempfile.mkdtemp(), "test_safety.db"))
os.environ.setdefault("SC_NOW", "2026-12-10T17:00:00")
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"
os.environ.pop("ADMIN_KEY", None)
os.environ.pop("DEVICE_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

import db  # noqa: E402
from main import app  # noqa: E402

c = TestClient(app)


def _reading(room=2, motion=False, ac=True, headers=None):
    return c.post(
        "/reading",
        headers=headers or {},
        json={"room_id": room, "temperature": 27.5, "motion": motion,
              "light_on": False, "fan_on": False, "ac_on": ac},
    )


def _create_pending_rec():
    c.post("/admin/reset")
    _reading(motion=True)
    for _ in range(3):
        _reading(motion=False)
    recs = [r for r in c.get("/recommendations").json() if r["status"] == "pending"]
    assert recs
    return recs[0]


def test_rechecks_motion_when_queued_command_collected():
    rec = _create_pending_rec()
    ap = c.post("/approve", json={"recommendation_id": rec["id"], "approved_by": "admin"})
    assert ap.status_code == 200 and ap.json()["status"] == "queued"

    # Someone walks into the room AFTER approval, BEFORE the board polls /command/next
    assert _reading(motion=True).status_code == 200

    nxt = c.get("/command/next", params={"room": 2})
    assert nxt.status_code == 200 and nxt.json()["command"] is None

    cmds = c.get("/commands").json()
    assert cmds[0]["status"] == "refused"
    assert "motion" in cmds[0]["detail"].lower()
    # Pending saving should no longer stay pending
    assert c.get("/savings").json()["pending_actions"] == 0


def test_refuses_approval_on_old_reading(monkeypatch):
    monkeypatch.setenv("SC_MAX_READING_AGE", "10")
    rec = _create_pending_rec()
    old_ts = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat(timespec="seconds")
    db.ex("UPDATE readings SET received_at=? WHERE room_id=2", (old_ts,))

    ap = c.post("/approve", json={"recommendation_id": rec["id"], "approved_by": "admin"})
    assert ap.status_code == 409
    assert "old" in ap.json()["detail"].lower()
    assert c.get("/commands").json()[0]["status"] == "refused"


def test_refuses_collection_on_old_reading(monkeypatch):
    monkeypatch.setenv("SC_MAX_READING_AGE", "10")
    rec = _create_pending_rec()
    ap = c.post("/approve", json={"recommendation_id": rec["id"], "approved_by": "admin"})
    assert ap.status_code == 200

    old_ts = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat(timespec="seconds")
    db.ex("UPDATE readings SET received_at=? WHERE room_id=2", (old_ts,))

    nxt = c.get("/command/next", params={"room": 2})
    assert nxt.status_code == 200 and nxt.json()["command"] is None
    assert c.get("/commands").json()[0]["status"] == "refused"


def test_expires_old_queued_commands(monkeypatch):
    monkeypatch.setenv("SC_COMMAND_TTL", "10")
    rec = _create_pending_rec()
    ap = c.post("/approve", json={"recommendation_id": rec["id"], "approved_by": "admin"})
    assert ap.status_code == 200

    old_cmd_ts = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat(timespec="seconds")
    db.ex("UPDATE commands SET created_at=? WHERE id=?", (old_cmd_ts, ap.json()["command_id"]))

    nxt = c.get("/command/next", params={"room": 2})
    assert nxt.status_code == 200 and nxt.json()["command"] is None
    cmds = c.get("/commands").json()
    assert cmds[0]["status"] == "expired"
    assert c.get("/savings").json()["pending_actions"] == 0


def test_admin_and_device_keys_protect_endpoints(monkeypatch):
    monkeypatch.setenv("ADMIN_KEY", "adm-123")
    monkeypatch.setenv("DEVICE_KEY", "dev-456")

    # Device endpoints reject missing/wrong key and allow valid key
    assert _reading().status_code == 401
    assert _reading(headers={"X-Device-Key": "wrong"}).status_code == 401
    assert _reading(headers={"X-Device-Key": "dev-456"}).status_code == 200

    assert c.get("/command/next", params={"room": 2}).status_code == 401
    assert c.get("/command/next", params={"room": 2}, headers={"X-Device-Key": "dev-456"}).status_code == 200

    # Admin endpoints reject missing/wrong key and allow valid key
    for method, path, body in [
        ("GET", "/settings", None),
        ("POST", "/settings", {"dry_run": False}),
        ("POST", "/replay/control", {"action": "play"}),
        ("POST", "/approve", {"recommendation_id": 1}),
        ("POST", "/reject", {"recommendation_id": 1}),
        ("POST", "/admin/reset", None),
    ]:
        fn = c.get if method == "GET" else c.post
        kwargs = {"json": body} if body is not None else {}
        assert fn(path, **kwargs).status_code == 401
        assert fn(path, headers={"X-Admin-Key": "wrong"}, **kwargs).status_code == 401

    assert c.get("/settings", headers={"X-Admin-Key": "adm-123"}).status_code == 200
    assert c.post("/replay/control", headers={"X-Admin-Key": "adm-123"}, json={"action": "play"}).status_code == 200
    assert c.post("/admin/reset", headers={"X-Admin-Key": "adm-123"}).status_code == 200
    assert c.get("/status").json()["admin_protected"] is True
    assert c.get("/status").json()["device_protected"] is True


def test_validation_rejects_bad_room_and_push_url():
    assert _reading(room=99).status_code == 400
    assert c.get("/command/next", params={"room": 99}).status_code == 400
    assert c.post("/settings", json={"push_url": "ftp://bad-url"}).status_code == 400
