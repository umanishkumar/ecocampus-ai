"""Full story test:  empty room -> AC on -> alert -> advice -> Approve -> AC off -> savings.
Run from backend/:   python -m pytest -q
"""
import os
import re
import sys
import tempfile

os.environ["SC_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["SC_NOW"] = "2026-12-10T17:00:00"  # no class running
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"  # tests never need Ollama
os.environ.pop("ADMIN_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

c = TestClient(app)


def reading(room=2, motion=False, ac=True):
    r = c.post("/reading", json={"room_id": room, "temperature": 27.5, "motion": motion,
                                 "light_on": False, "fan_on": False, "ac_on": ac})
    assert r.status_code == 200


def test_full_story_five_times():
    for _ in range(5):  # "run it 5 times in a row with no manual fixes"
        c.post("/admin/reset")
        reading(motion=True)
        for _ in range(3):
            reading(motion=False)                      # empty room, AC on
        alerts = c.get("/alerts?status=open").json()
        assert len(alerts) == 1 and alerts[0]["device"] == "ac"
        recs = [r for r in c.get("/recommendations").json() if r["status"] == "pending"]
        assert recs and recs[0]["rupees"] > 0
        assert c.get("/insights").json()["occupancy"]["empty"] == 1

        a = c.post("/approve", json={"recommendation_id": recs[0]["id"], "approved_by": "tester"})
        assert a.status_code == 200 and a.json()["status"] == "queued"

        # the board polls and receives the command
        nxt = c.get("/command/next", params={"room": 2}).json()["command"]
        assert nxt == {"id": nxt["id"], "room_id": 2, "device": "ac", "action": "off"}
        assert c.get("/command/next", params={"room": 2}).json()["command"] is None

        reading(ac=False)                              # new reading confirms it
        s = c.get("/savings").json()
        assert s["confirmed_actions"] == 1 and s["rupees"] > 0
        assert s["before_after"]["before"]["kwh"] >= 0
        assert s["before_after"]["after"]["kwh"] >= 0
        assert c.get("/alerts?status=open").json() == []
        log = c.get("/commands").json()
        assert log[0]["approved_by"] == "tester"


def test_refuses_when_motion():
    c.post("/admin/reset")
    reading(motion=True)
    for _ in range(3):
        reading(motion=False)
    rec = c.get("/recommendations").json()[0]
    reading(motion=True)  # somebody walks in; recommendation expires
    r = c.post("/approve", json={"recommendation_id": rec["id"]})
    assert r.status_code == 409


def test_dry_run_sends_nothing():
    c.post("/admin/reset")
    c.post("/settings", json={"dry_run": True})
    reading(motion=True)
    for _ in range(3):
        reading(motion=False)
    rec = c.get("/recommendations").json()[0]
    assert c.post("/approve", json={"recommendation_id": rec["id"]}).json()["status"] == "dry_run"
    assert c.get("/command/next", params={"room": 2}).json()["command"] is None
    c.post("/settings", json={"dry_run": False})


def test_other_endpoints_return_something():
    assert len(c.get("/rooms").json()) == 6
    assert c.get("/forecast").status_code in (200, 503)
    assert c.get("/replay").json()["window"]
    assert c.post("/whatif", json={"target": "labs", "off_hour": 17}).json()["baseline"]["kwh"] > 0
    for q in c.get("/chat/suggestions").json():
        assert c.post("/chat", json={"message": q}).json()["answer"]


def test_legacy_sbc_json_string_is_stored():
    c.post("/admin/reset")
    response = c.post("/", json='{"classroom":"A","motion":0,"temperature":429,"occupied":0}')
    assert response.status_code == 200
    body = response.json()
    assert body["room_id"] == 3
    room = next(r for r in c.get("/rooms").json() if r["room_id"] == 3)
    assert room["has_data"] is True


def test_no_alert_during_class(monkeypatch):
    monkeypatch.setenv("SC_NOW", "2026-12-10T09:30:00")
    c.post("/admin/reset")
    for _ in range(3):
        reading(motion=False)
    assert c.get("/alerts?status=open").json() == []


def test_admin_key(monkeypatch):
    monkeypatch.setenv("ADMIN_KEY", "secret")
    assert c.post("/admin/reset").status_code == 401
    assert c.post("/admin/reset", headers={"X-Admin-Key": "secret"}).status_code == 200


def test_remaining_endpoints_and_reject():
    c.post("/admin/reset")
    home = c.get("/")
    assert home.status_code == 200
    assert "http://" not in home.text and "https://" not in home.text
    for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"', home.text):
        assert c.get(asset).status_code == 200

    st = c.get("/status")
    assert st.status_code == 200 and "pt_online" in st.json()

    ig = c.get("/integrations")
    assert ig.status_code == 200 and len(ig.json()) == 5

    gs = c.get("/settings")
    assert gs.status_code == 200 and "mode" in gs.json()
    ps = c.post("/settings", json={"mode": "polling", "push_url": ""})
    assert ps.status_code == 200 and ps.json()["mode"] == "polling"

    rc = c.post("/replay/control", json={"action": "pause", "speed": 2})
    assert rc.status_code == 200 and rc.json()["playing"] is False and rc.json()["speed"] == 2.0
    assert c.post("/replay/control", json={"action": "play", "speed": 1}).json()["playing"] is True

    # reject flow
    reading(motion=True)
    for _ in range(3):
        reading(motion=False)
    rec = [r for r in c.get("/recommendations").json() if r["status"] == "pending"][0]
    rj = c.post("/reject", json={"recommendation_id": rec["id"], "rejected_by": "tester"})
    assert rj.status_code == 200 and rj.json()["ok"] is True
    assert c.post("/reject", json={"recommendation_id": rec["id"]}).status_code == 409

    esg = c.get("/report/esg")
    assert esg.status_code == 200 and "trees_equivalent_per_year" in esg.json()["confirmed"]
    esg_csv = c.get("/report/esg.csv")
    assert esg_csv.status_code == 200 and "text/csv" in esg_csv.headers["content-type"]
    assert "Smart Campus ESG Sustainability Report" in esg_csv.text
