"""Tests for 6-classroom support, two-way device commands, deduplication, and ACK."""
import os
import sys
import tempfile

os.environ.setdefault("SC_DB", os.path.join(tempfile.mkdtemp(), "test_two_way.db"))
os.environ.setdefault("SC_NOW", "2026-12-10T17:00:00")
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"
os.environ.pop("ADMIN_KEY", None)
os.environ.pop("DEVICE_KEY", None)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from main import app  # noqa: E402

c = TestClient(app)

SIX_CLASSROOMS = [
    ("C101", 3, 50),
    ("C102", 2, 40),
    ("C103", 4, 35),
    ("C104", 5, 45),
    ("LAB01", 1, 42),
    ("LIB01", 6, 20),
]


def test_six_classrooms_independent_readings_and_occupancy_count():
    c.post("/admin/reset")
    for code, _rid, students in SIX_CLASSROOMS:
        res = c.post(
            "/reading",
            json={
                "room_id": code,
                "temperature": 25.5,
                "motion": True,
                "occupancy_count": students,
                "light_on": True,
                "fan_on": True,
                "ac_on": False,
            },
        )
        assert res.status_code == 200
        assert res.json()["room_code"] == code

    rooms = {r["room_code"]: r for r in c.get("/rooms").json()}
    assert set(rooms.keys()) == {"C101", "C102", "C103", "C104", "LAB01", "LIB01"}
    for code, _rid, students in SIX_CLASSROOMS:
        assert rooms[code]["has_data"] is True
        assert rooms[code]["motion"] is True
        assert rooms[code]["occupancy_count"] == students
        assert rooms[code]["fan_on"] is True


def test_two_way_direct_commands_on_off_and_ack():
    c.post("/admin/reset")
    # Room C101 is occupied, fan is OFF
    c.post(
        "/reading",
        json={
            "room_id": "C101",
            "temperature": 24.0,
            "motion": True,
            "occupancy_count": 50,
            "light_on": True,
            "fan_on": False,
            "ac_on": False,
        },
    )

    # Backend sends FAN_ON
    r_on = c.post(
        "/command",
        json={
            "room_id": "C101",
            "device_id": "FAN_C101",
            "device_type": "fan",
            "command": "ON",
        },
    )
    assert r_on.status_code == 200
    body_on = r_on.json()
    assert body_on["deduplicated"] is False
    assert body_on["status"] == "queued"
    cmd_id = body_on["command_id"]

    # Duplicate FAN_ON while queued is deduplicated
    r_dup = c.post(
        "/command",
        json={
            "room_id": "C101",
            "device_id": "FAN_C101",
            "device_type": "fan",
            "command": "ON",
        },
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["deduplicated"] is True
    assert r_dup.json()["command_id"] == cmd_id

    # SBC polls /command/next?room=C101
    nxt = c.get("/command/next", params={"room": "C101"}).json()
    assert nxt["command"]["device"] == "fan"
    assert nxt["command"]["action"] == "on"
    assert nxt["meta"]["room_code"] == "C101"
    assert nxt["meta"]["device_id"] == "FAN_C101"

    # SBC acknowledges execution and posts updated fan_on=True
    ack = c.post("/command/ack", json={"command_id": cmd_id, "status": "executed"})
    assert ack.status_code == 200 and ack.json()["ack_status"] == "executed"

    c.post(
        "/reading",
        json={
            "room_id": "C101",
            "temperature": 24.0,
            "motion": True,
            "occupancy_count": 50,
            "light_on": True,
            "fan_on": True,
            "ac_on": False,
        },
    )
    rooms = {r["room_code"]: r for r in c.get("/rooms").json()}
    assert rooms["C101"]["fan_on"] is True

    # Backend sends FAN_OFF even while occupied (explicit operator command)
    r_off = c.post(
        "/command",
        json={
            "room_id": "C101",
            "device_id": "FAN_C101",
            "device_type": "fan",
            "command": "OFF",
        },
    )
    assert r_off.status_code == 200
    nxt_off = c.get("/command/next", params={"room": "C101"}).json()
    assert nxt_off["command"]["action"] == "off"


def test_command_validation_and_packet_tracer_tokens():
    c.post("/admin/reset")
    assert c.post("/command", json={"room_id": "UNKNOWN", "device_type": "fan", "command": "ON"}).status_code == 400
    assert c.post("/command", json={"room_id": "C101", "device_type": "heater", "command": "ON"}).status_code == 400
    assert c.post("/command", json={"room_id": "C101", "device_type": "fan", "command": "BLINK"}).status_code == 400

    # Legacy /packet-tracer/reading receives FAN_ON token
    c.post("/command", json={"room_id": "C101", "device_type": "fan", "command": "ON"})
    pt_res = c.post(
        "/packet-tracer/reading",
        json={
            "classroom": "C101",
            "motion": 1,
            "temperature": 650,
            "occupied": True,
            "light_on": True,
            "fan_on": False,
            "ac_on": False,
            "occupancy_count": 50,
        },
    )
    assert pt_res.status_code == 200
    assert pt_res.text == "FAN_ON"


def test_packet_tracer_string_encoded_json_body():
    c.post("/admin/reset")
    raw_str = (
        '{"room_id":"LAB01","temperature":0.0,"motion":true,'
        '"occupancy_count":42,"light_on":false,"fan_on":false,"ac_on":false}'
    )
    res = c.post("/reading", json=raw_str)
    assert res.status_code == 200
    assert res.json()["room_code"] == "LAB01"
    rooms = {r["room_code"]: r for r in c.get("/rooms").json()}
    assert rooms["LAB01"]["occupancy_count"] == 42

    cmd = c.post("/command", json={"room_id": "LAB01", "device_type": "fan", "command": "ON"}).json()
    ack_str = f'{{"command_id":{cmd["command_id"]},"status":"executed","detail":"ok"}}'
    ack_res = c.post("/command/ack", json=ack_str)
    assert ack_res.status_code == 200
    assert ack_res.json()["ack_status"] == "executed"

    # Also test text/plain Content-Type (as sent by Packet Tracer RealHTTPClient)
    res_plain = c.post("/reading", content=raw_str, headers={"Content-Type": "text/plain"})
    assert res_plain.status_code == 200
    assert res_plain.json()["room_code"] == "LAB01"
