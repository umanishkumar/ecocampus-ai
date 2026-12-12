"""Phase 4 integration and Packet Tracer end-to-end tests.
Uses temporary in-test teammate modules (does NOT write ml/api.py or energy/api.py).
"""
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

os.environ.setdefault("SC_DB", os.path.join(tempfile.mkdtemp(), "test_int.db"))
os.environ.setdefault("SC_NOW", "2026-12-10T17:00:00")
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"
os.environ.pop("ADMIN_KEY", None)
os.environ.pop("DEVICE_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

import integrations as ig  # noqa: E402
from main import app  # noqa: E402

c = TestClient(app)


def _install_fake_teammate_pkg(monkeypatch, ml_code: str, energy_code: str):
    tmp = tempfile.mkdtemp()
    for pkg, body in (("ml", ml_code), ("energy", energy_code)):
        pdir = os.path.join(tmp, pkg)
        os.makedirs(pdir, exist_ok=True)
        with open(os.path.join(pdir, "__init__.py"), "w") as f:
            f.write("")
        with open(os.path.join(pdir, "api.py"), "w") as f:
            f.write(body)
    for m in ("ml", "ml.api", "energy", "energy.api"):
        sys.modules.pop(m, None)
    monkeypatch.syspath_prepend(tmp)
    ig.reload()
    return tmp


def _restore_teammates():
    for m in ("ml", "ml.api", "energy", "energy.api"):
        sys.modules.pop(m, None)
    ig.reload()


def test_real_teammate_modules_connect_and_flip_status(monkeypatch):
    ml_code = """
def forecast(building, hours):
    return [10.0 + i for i in range(hours)]

def detect_wastage(readings):
    latest = [r for r in readings if r["room_id"] == 2][-1:]
    if latest and not latest[0]["motion"] and latest[0]["ac_on"]:
        return [{"room_id": 2, "device": "ac", "type": "ml_alert", "message": "ML: Lab 2 AC wasted"}]
    return []

def recommend(alert):
    return {"action": "off", "kwh": 4.5, "rupees": 36.0, "co2": 3.69, "reason": "ML model advice"}
"""
    energy_code = """
def room_power(reading):
    return 2.25 if reading.get("ac_on") else 0.05

def what_if(scenario):
    return {
        "baseline": {"kwh": 80.0, "rupees": 640.0, "co2": 65.6},
        "new": {"kwh": 20.0, "rupees": 160.0, "co2": 16.4},
    }
"""
    try:
        _install_fake_teammate_pkg(monkeypatch, ml_code, energy_code)
        st = c.get("/integrations").json()
        assert all(v == "real" for v in st.values())

        c.post("/admin/reset")
        assert c.get("/forecast").json()["next_hours"] == [10.0, 11.0, 12.0, 13.0, 14.0, 15.0]
        c.post("/reading", json={"room_id": 2, "temperature": 27.5, "motion": False,
                                 "light_on": False, "fan_on": False, "ac_on": True})
        rooms = {r["room_id"]: r for r in c.get("/rooms").json()}
        assert rooms[2]["kw_now"] == 2.25
        alerts = c.get("/alerts?status=open").json()
        assert alerts[0]["message"] == "ML: Lab 2 AC wasted"
        recs = c.get("/recommendations").json()
        assert recs[0]["rupees"] == 36.0
        assert "ML model advice" in recs[0]["reason"]
        wi = c.post("/whatif", json={"target": "labs", "off_hour": 17}).json()
        assert wi["baseline"]["kwh"] == 80.0 and wi["new"]["kwh"] == 20.0
    finally:
        monkeypatch.undo()
        _restore_teammates()
    restored = c.get("/integrations").json()
    assert restored["detect_wastage"] == "real"
    assert restored["recommend"] == "real"
    assert restored["room_power"] == "real"
    assert restored["what_if"] == "real"


def test_person4_energy_package_and_optimizer():
    st = c.get("/integrations").json()
    assert st["room_power"] == "real"
    assert st["what_if"] == "real"

    wi = c.post("/whatif", json={"target": "labs", "off_hour": 17, "ac_temp_c": 26})
    assert wi.status_code == 200
    body = wi.json()
    assert body["baseline"]["kwh"] > body["new"]["kwh"]
    assert body["scenario"]["ac_temp_c"] == 26.0

    campus = c.get("/api/energy/campus")
    assert campus.status_code == 200 and len(campus.json()["rooms"]) == 5

    opt = c.get("/api/energy/optimize?day=Mon")
    assert opt.status_code == 200
    assert opt.json()["summary"]["peak_reduction_kw"] >= 0
    assert opt.json()["summary"]["kwh_saved"] >= 0


def test_person3_ml_package_analyze_and_summary():
    st = c.get("/integrations").json()
    assert st["forecast"] in ("real", "unavailable")
    assert st["detect_wastage"] == "real"
    assert st["recommend"] == "real"

    summary = c.get("/api/ml/summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["available"] in (True, False)
    if body["available"]:
        assert body["administrator_approval_required"] is True
        assert len(body["series"]) > 0 and len(body["recommendations"]) > 0

        payload = ig.default_ml_payload(source_mode="historical_replay", building_id="D-Block")
        res = c.post("/api/ml/analyze", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert data["forecast"]["predicted_kwh"] > 0
        assert data["control_commands"] == []
        assert data["administrator_approval_required"] is True

    bad = c.post("/api/ml/analyze", json={"source_mode": "bad_mode"})
    assert bad.status_code in (400, 503)


def test_bad_teammate_outputs_raise_errors(monkeypatch):
    ml_code = """
def forecast(building, hours):
    return ["bad", "data"]  # wrong type and length

def detect_wastage(readings):
    return [{"room_id": 999, "device": "ac", "message": "bad room"}]  # invalid room_id

def recommend(alert):
    raise RuntimeError("model file missing")
"""
    energy_code = """
def room_power(reading):
    return True  # bool must not pass as float

def what_if(scenario):
    return {"baseline": {"kwh": -5}}  # negative & incomplete
"""
    try:
        _install_fake_teammate_pkg(monkeypatch, ml_code, energy_code)
        c.post("/admin/reset")
        for _ in range(3):
            assert c.post("/reading", json={"room_id": 2, "temperature": 27.5, "motion": False,
                                            "light_on": False, "fan_on": False, "ac_on": True}).status_code == 503
        assert c.get("/forecast").status_code == 503
        assert c.get("/rooms").status_code == 503
        assert c.post("/whatif", json={"target": "labs", "off_hour": 17}).status_code == 503

        details = c.get("/integrations/details").json()
        assert details["forecast"]["errors"] >= 1
        assert details["detect_wastage"]["errors"] >= 1
        assert details["room_power"]["errors"] >= 1
        assert details["what_if"]["errors"] >= 1
    finally:
        monkeypatch.undo()
        _restore_teammates()


def test_packet_tracer_push_and_fallback_end_to_end(monkeypatch):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length))
            received.append({"body": body, "key": self.headers.get("X-Device-Key", "")})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"ok":true}')

        def log_message(self, *_args):
            pass

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()

    try:
        monkeypatch.setenv("DEVICE_KEY", "pt-secret")
        c.post("/admin/reset")
        c.post("/settings", json={"mode": "push", "push_url": f"http://127.0.0.1:{port}/command"})

        hdrs = {"X-Device-Key": "pt-secret"}
        for motion in (True, False, False, False):
            assert c.post("/reading", headers=hdrs, json={
                "room_id": 2, "temperature": 27.5, "motion": motion,
                "light_on": False, "fan_on": False, "ac_on": True,
            }).status_code == 200

        assert c.get("/status").json()["pt_online"] is True
        rec = [r for r in c.get("/recommendations").json() if r["status"] == "pending"][0]
        ap = c.post("/approve", json={"recommendation_id": rec["id"], "approved_by": "pt-admin"})
        assert ap.status_code == 200 and ap.json()["status"] == "sent"
        assert received == [{"body": {"room_id": 2, "device": "ac", "action": "off"}, "key": "pt-secret"}]

        # Confirm AC turned off -> savings confirmed
        c.post("/reading", headers=hdrs, json={
            "room_id": 2, "temperature": 27.5, "motion": False,
            "light_on": False, "fan_on": False, "ac_on": False,
        })
        assert c.get("/savings").json()["confirmed_actions"] == 1

        # Now test unreachable push_url -> gracefully queues for polling
        c.post("/admin/reset")
        c.post("/settings", json={"mode": "push", "push_url": "http://127.0.0.1:1/unreachable"})
        for motion in (True, False, False, False):
            c.post("/reading", headers=hdrs, json={
                "room_id": 2, "temperature": 27.5, "motion": motion,
                "light_on": False, "fan_on": False, "ac_on": True,
            })
        rec2 = [r for r in c.get("/recommendations").json() if r["status"] == "pending"][0]
        ap2 = c.post("/approve", json={"recommendation_id": rec2["id"], "approved_by": "pt-admin"})
        assert ap2.status_code == 200 and ap2.json()["status"] == "queued"
        cmd = c.get("/command/next", params={"room": 2}, headers=hdrs).json()["command"]
        assert cmd["device"] == "ac" and cmd["action"] == "off"
    finally:
        c.post("/settings", json={"mode": "polling", "push_url": ""})
        srv.shutdown()
        srv.server_close()


def test_packet_tracer_sbc_adapter_and_approved_command():
    c.post("/admin/reset")
    c.post("/settings", json={"mode": "polling", "push_url": ""})

    def post_sbc_reading(occupied, ac_on):
        return c.post("/packet-tracer/reading", json={
            "classroom": "B",
            "motion": 1023 if occupied else 0,
            "temperature": 605,
            "occupied": int(occupied),
            "light_on": int(occupied),
            "fan_on": int(occupied),
            "ac_on": int(ac_on),
        })

    for occupied in (True, False, False, False):
        response = post_sbc_reading(occupied, ac_on=True)
        assert response.status_code == 200
        assert response.text == "OK"

    room = next(room for room in c.get("/rooms").json() if room["room_id"] == 2)
    assert room["motion"] is False
    assert room["temperature"] == 22.0
    assert room["ac_on"] is True
    assert c.get("/status").json()["pt_online"] is True

    recommendation = next(
        rec for rec in c.get("/recommendations").json()
        if rec["room_id"] == 2 and rec["device"] == "ac" and rec["status"] == "pending"
    )
    approved = c.post("/approve", json={"recommendation_id": recommendation["id"]})
    assert approved.status_code == 200
    assert approved.json()["status"] == "queued"

    response = post_sbc_reading(occupied=False, ac_on=True)
    assert response.status_code == 200
    assert response.text == "AC_OFF"

    response = post_sbc_reading(occupied=False, ac_on=False)
    assert response.status_code == 200
    assert response.text == "OK"
    assert c.get("/savings").json()["confirmed_actions"] == 1


def test_packet_tracer_sbc_adapter_obeys_device_key(monkeypatch):
    monkeypatch.setenv("DEVICE_KEY", "pt-secret")
    response = c.post("/packet-tracer/reading", json={
        "classroom": "A",
        "motion": 0,
        "temperature": 605,
        "occupied": 0,
        "light_on": 0,
        "fan_on": 0,
        "ac_on": 0,
    })
    assert response.status_code == 401
