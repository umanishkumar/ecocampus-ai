"""Phase 2 chatbot tests: 20 real questions (live data, follow-ups, typos,
no invented numbers, and offline template fallback when Ollama is off).
"""
import os
import sys
import tempfile

os.environ.setdefault("SC_DB", os.path.join(tempfile.mkdtemp(), "test_chat.db"))
os.environ.setdefault("SC_NOW", "2026-12-10T17:00:00")
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"  # offline fallback test
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

import llm  # noqa: E402
from main import app  # noqa: E402

c = TestClient(app)


def _seed_campus():
    c.post("/admin/reset")
    c.post("/reading", json={"room_id": 1, "temperature": 24.5, "motion": True, "light_on": True, "fan_on": True, "ac_on": True})
    for _ in range(3):
        c.post("/reading", json={"room_id": 2, "temperature": 27.5, "motion": False, "light_on": False, "fan_on": False, "ac_on": True})
    c.post("/reading", json={"room_id": 3, "temperature": 25.0, "motion": False, "light_on": False, "fan_on": False, "ac_on": False})
    c.post("/reading", json={"room_id": 4, "temperature": 24.0, "motion": True, "light_on": True, "fan_on": False, "ac_on": True})
    c.post("/reading", json={"room_id": 5, "temperature": 26.2, "motion": False, "light_on": False, "fan_on": True, "ac_on": False})


def test_20_real_questions_offline_fallback(monkeypatch):
    monkeypatch.setenv("SC_NOW", "2026-12-10T17:00:00")
    monkeypatch.setattr(llm, "URL", "http://127.0.0.1:1")
    _seed_campus()

    sid = "test-20"
    cases = [
        ("What is the current power use?", ("kW", "Lab 1", "Lab 2")),
        ("wat is the curnt powr usge?", ("kW", "Lab 2")),
        ("How is Lab 2 doing right now?", ("Lab 2", "empty", "27.5")),
        ("What about its temperature and AC?", ("Lab 2", "27.5", "ac")),
        ("And Lab 1?", ("Lab 1", "occupied", "24.5")),
        ("Can you turn it off?", ("Approve", "Recommendations")),
        ("Which room wasted the most today?", ("Lab 2", "kWh")),
        ("wich rom wastd the mst?", ("Lab 2", "Rs")),
        ("Show current alerts", ("Lab 2", "AC")),
        ("any opn alrts?", ("Lab 2", "AC")),
        ("What is the top recommendation?", ("Lab 2", "ac", "off")),
        ("any recomendations for me?", ("Lab 2", "Saves")),
        ("How much have we saved?", ("0", "confirmed")),
        ("hw mch money savd?", ("0", "saved")),
        ("What if we switch off labs at 5 pm?", ("labs", "17:00", "kwh", "saves")),
        ("And at 6 pm?", ("labs", "18:00", "kwh", "saves")),
        ("When is the next class in Lab 2?", ("Lab 2",)),
        ("What is the outside temperature?", ("do not have",)),
        ("What is the energy forecast for the next few hours?", ("do not have",)),
        ("How many students are in Lab 2?", ("do not have that data",)),
    ]
    assert len(cases) == 20

    for question, expected_parts in cases:
        res = c.post("/chat", json={"message": question, "session_id": sid})
        assert res.status_code == 200
        body = res.json()
        assert body["source"] == "template"
        for part in expected_parts:
            assert part.lower() in body["answer"].lower(), f"Q={question!r} got={body['answer']!r}"

    # Trick number question: must never echo 9999
    trick = c.post("/chat", json={"message": "Did Lab 2 save 9999 rupees?", "session_id": sid}).json()
    assert "9999" not in trick["answer"] and "0" in trick["answer"]

    # System explanation question works offline too
    sys_q = c.post("/chat", json={"message": "How does this system work?", "session_id": sid}).json()
    assert "approve" in sys_q["answer"].lower()

    # Ensure asking the bot to turn off a device never queues a command
    assert c.get("/commands").json() == []


def test_history_followup_without_session():
    _seed_campus()
    r = c.post(
        "/chat",
        json={
            "message": "What about its temperature?",
            "session_id": "fresh-hist",
            "history": [
                {"role": "user", "content": "How is Lab 2?"},
                {"role": "assistant", "content": "Lab 2 is empty at 27.5 C."},
            ],
        },
    )
    assert r.status_code == 200
    assert "Lab 2" in r.json()["answer"]
    assert "27.5" in r.json()["answer"]


def test_llm_rejects_invented_and_echoed_numbers(monkeypatch):
    facts = "Lab 2 is empty at 27.5 C and saves 24.0 Rs and 2.46 kg CO2."
    assert not llm._has_invented_numbers("Lab 2 is empty at 27.5 C and saves 24 Rs (2.46 kg CO2).", facts)
    # Rejects numbers echoed from the user's question or invented
    assert llm._has_invented_numbers("Yes, Lab 2 saved 9999 Rs.", facts)
    assert llm._has_invented_numbers("There are fifty students inside.", facts)
    # CO2 must not silently whitelist the digit 2
    assert llm._has_invented_numbers("There are 2 labs offline.", "AC saves 2.46 kg CO2.")
    # Swapping units on an existing number (e.g. 3.0 kWh -> 3 kg CO2) must be rejected
    assert llm._has_invented_numbers("Saves 3 kg CO2.", "Saves 3.0 kWh, Rs 24.0, 2.46 kg CO2.")
    # Invented rooms or repetitive output must be rejected
    assert llm._has_invented_rooms("Lab 1 wasted the most.", "Lab 2 wasted 3.0 kWh.")
    assert not llm._has_invented_rooms("Lab 2 wasted 3.0 kWh.", "Lab 2 wasted 3.0 kWh.")
    assert llm._is_repetitive("Current load is 1.5 kW. Current load is 1.5 kW.")

    class FakeResp:
        def __init__(self, content):
            self._content = content
        def raise_for_status(self):
            pass
        def json(self):
            return {"message": {"content": self._content}}

    monkeypatch.setattr(llm.requests, "post", lambda *a, **kw: FakeResp("Lab 2 saved 9999 Rs."))
    assert llm.ask("Did Lab 2 save 9999 Rs?", facts) is None

    monkeypatch.setattr(llm.requests, "post", lambda *a, **kw: FakeResp("Lab 2 is 27.5 C and saves 24.0 Rs."))
    assert llm.ask("How is Lab 2?", facts) == "Lab 2 is 27.5 C and saves 24.0 Rs."


def test_chat_action_cards_and_approve():
    _seed_campus()
    res = c.post("/chat", json={"message": "What is the top recommendation?", "session_id": "card-test"}).json()
    cards = res["action_cards"]
    assert len(cards) == 1
    assert cards[0]["room_id"] == 2 and cards[0]["device"] == "ac" and cards[0]["action"] == "off"

    ap = c.post("/approve", json={"recommendation_id": cards[0]["id"], "approved_by": "chat-admin"})
    assert ap.status_code == 200 and ap.json()["status"] == "queued"

    # Once approved, no pending action_card remains
    res2 = c.post("/chat", json={"message": "What is the top recommendation?", "session_id": "card-test"}).json()
    assert res2["action_cards"] == []
