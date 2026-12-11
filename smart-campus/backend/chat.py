"""Chatbot. Facts and numbers come ONLY from our own data. A local Ollama model
re-words them (see llm.py); if Ollama is off, the plain template answer is used.
"""
import re

import db
import integrations as ig
import llm
from config import ROOMS

SUGGESTIONS = [
    "Which room wasted the most today?",
    "What is the current power use?",
    "Show current alerts",
    "What is the top recommendation?",
    "How much have we saved?",
    "What if we switch off labs at 5 pm?",
    "What if we switch off classrooms at 4 pm?",
]


def _name(room_id):
    return ROOMS.get(room_id, {}).get("name", f"Room {room_id}")


def _latest_readings():
    return db.q("SELECT * FROM readings WHERE id IN (SELECT MAX(id) FROM readings GROUP BY room_id)")


def _facts() -> str:
    """Short snapshot of the campus for open questions."""
    lines = []
    for r in _latest_readings():
        on = ", ".join(d for d in ("light", "fan", "ac") if r[f"{d}_on"]) or "nothing"
        who = "occupied" if r["motion"] else "empty"
        lines.append(f"{_name(r['room_id'])}: {who}, {r['temperature']} C, on: {on}.")
    lines += [a["message"] + "." for a in db.q("SELECT message FROM alerts WHERE status='open'")]
    return " ".join(lines) or "No live readings yet."


def answer(message: str) -> dict:
    m = message.lower()
    data = {}

    if "what if" in m or "switch off" in m or "turn off" in m:
        target = "labs" if "lab" in m else "classrooms" if "class" in m else "all"
        hit = re.search(r"(\d{1,2})\s*(am|pm)?", m)
        hour = 17
        if hit:
            hour = int(hit.group(1))
            if hit.group(2) == "pm" and hour < 12:
                hour += 12
        r = ig.what_if({"target": target, "off_hour": hour})
        b, n = r["baseline"], r["new"]
        data = r
        text = (f"If we switch off {target} at {hour}:00, daily use drops from {b['kwh']} kWh to "
                f"{n['kwh']} kWh. That saves {round(b['kwh'] - n['kwh'], 1)} kWh, "
                f"Rs {round(b['rupees'] - n['rupees'], 0):.0f} and "
                f"{round(b['co2'] - n['co2'], 1)} kg CO2 per day.")

    elif "wasted" in m or "most" in m or "worst" in m:
        rows = db.q("""SELECT room_id, SUM(kwh) kwh, SUM(rupees) rupees, COUNT(*) n
                       FROM recommendations GROUP BY room_id ORDER BY rupees DESC""")
        if not rows:
            text = "No wastage has been detected yet."
        else:
            t = rows[0]
            text = (f"{_name(t['room_id'])} wasted the most: {t['n']} wastage event(s), about "
                    f"{round(t['kwh'], 2)} kWh (Rs {round(t['rupees'], 2)}).")
            data = rows

    elif "alert" in m:
        rows = db.q("SELECT * FROM alerts WHERE status='open' ORDER BY id DESC")
        text = ("No open alerts right now." if not rows else
                f"{len(rows)} open alert(s): " + "; ".join(r["message"] for r in rows[:3]))
        data = rows

    elif "recommend" in m or "advice" in m or "suggest" in m:
        rows = db.q("SELECT * FROM recommendations WHERE status='pending' ORDER BY rupees DESC")
        if not rows:
            text = "There are no pending recommendations."
        else:
            t = rows[0]
            text = (f"Top recommendation: switch {t['action']} the {t['device']} in {_name(t['room_id'])}. "
                    f"Saves {t['kwh']} kWh, Rs {t['rupees']}, {t['co2']} kg CO2. {t['reason']}")
            data = rows

    elif "sav" in m:
        s = db.one("""SELECT COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(rupees),0) rupees,
                      COALESCE(SUM(co2),0) co2, COUNT(*) n FROM savings WHERE status='confirmed'""")
        text = (f"So far {s['n']} action(s) are confirmed: {round(s['kwh'], 2)} kWh, "
                f"Rs {round(s['rupees'], 2)} and {round(s['co2'], 2)} kg CO2 saved.")
        data = s

    elif any(w in m for w in ("power", "consum", "usage", "energy", "kw")):
        rows = _latest_readings()
        total = round(sum(ig.room_power(r) for r in rows), 2)
        text = (f"Current load across {len(rows)} room(s) is {total} kW." if rows
                else "No live readings yet.")
        data = {"total_kw": total}

    else:
        text = "I can answer about power use, alerts, recommendations, savings and what-if scenarios. Try a suggested question."
        reply = llm.ask(message, _facts())
        return {"answer": reply or text, "data": data, "source": "ollama" if reply else "template"}

    reply = llm.ask(message, text)
    return {"answer": reply or text, "data": data, "source": "ollama" if reply else "template"}
