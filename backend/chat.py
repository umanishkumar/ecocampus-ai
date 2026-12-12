"""Chatbot. Facts and numbers come ONLY from our own data. A local Ollama model
(campus-bot) re-words them (see llm.py); if Ollama is off or invents numbers,
the deterministic template answer is used. Supports live data, follow-ups, and typos.
"""
import difflib
import re

import context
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

PROJECT = (
    "This is a smart campus energy system for Lab 1, Lab 2, Classroom 1, "
    "Classroom 2 and Library. It raises an alert when a device is on in an "
    "empty room with no class running or starting soon. An admin must approve "
    "before anything is switched off. Savings count only after a new reading "
    "shows the device is off."
)

_SHORTHAND = {
    "wat": "what", "wht": "what", "wich": "which", "whch": "which",
    "hw": "how", "mch": "much", "curnt": "current", "currnt": "current",
    "curent": "current", "powr": "power", "pwr": "power", "usge": "usage",
    "usg": "usage", "rom": "room", "rms": "rooms", "rm": "room",
    "alrt": "alert", "alrts": "alerts", "rec": "recommend", "recs": "recommendations",
    "recomend": "recommend", "reccomend": "recommend",
    "recomendation": "recommendation", "recomendations": "recommendations",
    "reccomendation": "recommendation", "reccomendations": "recommendations",
    "savd": "saved", "savng": "saving", "savngs": "savings",
    "temp": "temperature", "temprature": "temperature", "tempratur": "temperature",
    "cls": "classroom", "clssroom": "classroom", "clasroom": "classroom",
    "classrom": "classroom", "clss": "class", "lib": "library", "libary": "library",
    "tt": "timetable", "timtable": "timetable", "sched": "schedule",
    "forcast": "forecast", "forcaste": "forecast",
    "weathr": "weather", "wether": "weather",
    "wastd": "wasted", "wast": "waste", "wastge": "wastage",
    "swich": "switch", "swtch": "switch", "trn": "turn",
    "occ": "occupied", "occupid": "occupied", "ocupied": "occupied",
    "empt": "empty", "emty": "empty", "stats": "status", "stat": "status",
    "devic": "device", "devics": "devices", "lit": "light", "lites": "lights",
    "shw": "show", "opn": "open", "nxt": "next",
}

_VOCAB = (
    "what", "which", "power", "current", "usage", "consumption", "energy", "load",
    "room", "rooms", "lab", "labs", "classroom", "classrooms", "library",
    "alert", "alerts", "recommend", "recommendation", "recommendations", "advice", "suggest",
    "save", "saved", "saving", "savings", "rupees", "money",
    "waste", "wasted", "wastage", "worst", "most",
    "temperature", "outside", "weather", "timetable", "schedule", "class", "classes",
    "forecast", "expected", "predict", "occupied", "empty", "vacant", "motion",
    "switch", "turn", "light", "lights", "fan", "fans", "status", "next",
    "hours", "runtime", "running", "pattern", "patterns", "often",
)

_FOLLOWUP_CUES = (
    "it", "its", "that", "there", "same", "and", "also", "what about", "how about", "why",
)

_SESSIONS: dict[str, dict] = {}


def reset_sessions():
    _SESSIONS.clear()


def _name(room_id):
    return ROOMS.get(room_id, {}).get("name", f"Room {room_id}")


def _pending_cards(room_id: int | None = None, limit: int = 2) -> list[dict]:
    rows = db.q("SELECT * FROM recommendations WHERE status='pending' ORDER BY rupees DESC, id DESC")
    if room_id is not None:
        filtered = [r for r in rows if r["room_id"] == room_id]
        rows = filtered or rows
    return [
        {
            "id": r["id"],
            "room_id": r["room_id"],
            "room_name": _name(r["room_id"]),
            "device": r["device"],
            "action": r["action"],
            "kwh": r["kwh"],
            "rupees": r["rupees"],
            "co2": r["co2"],
            "reason": r["reason"],
            "status": r["status"],
        }
        for r in rows[:limit]
    ]


def _latest_readings():
    return db.q("SELECT * FROM readings WHERE id IN (SELECT MAX(id) FROM readings GROUP BY room_id)")


def _normalize(text: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    out = []
    for tok in tokens:
        tok = _SHORTHAND.get(tok, tok)
        if len(tok) >= 4 and tok not in _VOCAB and not tok.isdigit():
            match = difflib.get_close_matches(tok, _VOCAB, n=1, cutoff=0.76)
            if match:
                tok = match[0]
        out.append(tok)
    return " ".join(out)


def _has_any(tokens: set[str], norm: str, words) -> bool:
    return any((w in norm if " " in w else w in tokens) for w in words)


def _extract_room(norm: str, tokens: set[str], ctx: dict) -> int | None:
    patterns = [
        (r"\b(?:lab\s*1|room\s*1)\b", 1),
        (r"\b(?:lab\s*2|room\s*2)\b", 2),
        (r"\b(?:classroom\s*1|class\s*1|room\s*3)\b", 3),
        (r"\b(?:classroom\s*2|class\s*2|room\s*4)\b", 4),
        (r"\b(?:library|room\s*5)\b", 5),
    ]
    for pat, rid in patterns:
        if re.search(pat, norm):
            return rid
    campus_wide = {
        "alerts", "alert", "recommendations", "recommendation", "recommend",
        "savings", "saved", "saving", "save", "wastage", "wasted", "waste",
        "most", "worst", "forecast", "outside", "weather", "rooms", "all",
    }
    room_attrs = {"ac", "fan", "fans", "light", "lights", "temperature", "timetable", "schedule", "class"}
    if ctx.get("room_id") and not (tokens & campus_wide):
        if _has_any(tokens, norm, _FOLLOWUP_CUES) or bool(tokens & room_attrs):
            return ctx["room_id"]
    return None


def _parse_hour(norm: str) -> int | None:
    hit = re.search(r"\b(\d{1,2})(?::\d{2})?\s*(am|pm)?\b", norm)
    if not hit:
        return None
    hour = int(hit.group(1))
    ampm = hit.group(2)
    if ampm == "pm" and hour < 12:
        hour += 12
    elif ampm == "am" and hour == 12:
        hour = 0
    if 0 <= hour <= 23:
        return hour
    return None


def _facts() -> str:
    """Compact live snapshot of the campus for open questions (no raw ISO dates)."""
    parts = [PROJECT]
    rows = _latest_readings()
    if rows:
        total_kw = round(sum(ig.room_power(r) for r in rows), 2)
        parts.append(f"Total live power across {len(rows)} rooms is {total_kw} kW.")
        for r in rows:
            on = ", ".join(d for d in ("light", "fan", "ac") if r[f"{d}_on"]) or "nothing"
            who = "occupied" if r["motion"] else "empty"
            kw = ig.room_power(r)
            _, _, note = context.room_schedule(r["room_id"])
            parts.append(
                f"{_name(r['room_id'])}: {who}, {r['temperature']} C, on: {on}, {kw} kW, schedule: {note}."
            )
    else:
        parts.append("No live readings yet.")

    outside = context.outside_temp()
    if outside is not None:
        parts.append(f"Outside temperature is {outside} C.")
    else:
        parts.append("Outside temperature is not configured.")

    alerts = db.q("SELECT message FROM alerts WHERE status='open' ORDER BY id DESC")
    if alerts:
        parts.append(f"{len(alerts)} open alerts: " + "; ".join(a["message"] for a in alerts[:3]) + ".")
    else:
        parts.append("0 open alerts.")

    recs = db.q("SELECT * FROM recommendations WHERE status='pending' ORDER BY rupees DESC")
    if recs:
        t = recs[0]
        parts.append(
            f"Top recommendation: switch {t['action']} {t['device']} in {_name(t['room_id'])} "
            f"(saves {t['kwh']} kWh, Rs {t['rupees']}, {t['co2']} kg CO2)."
        )

    sav = db.one(
        """SELECT COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(rupees),0) rupees,
                  COALESCE(SUM(co2),0) co2, COUNT(*) n FROM savings WHERE status='confirmed'"""
    )
    parts.append(
        f"Confirmed savings: {sav['n']} actions, {round(sav['kwh'], 2)} kWh, "
        f"Rs {round(sav['rupees'], 2)}, {round(sav['co2'], 2)} kg CO2."
    )
    return " ".join(parts)


def _room_summary_text(rid: int, rows_by_id: dict) -> tuple[str, dict]:
    r = rows_by_id.get(rid)
    busy, _, note = context.room_schedule(rid)
    if not r:
        return f"No live readings yet for {_name(rid)}. Timetable: {note}.", {"room_id": rid, "has_data": False}
    on = ", ".join(d for d in ("light", "fan", "ac") if r[f"{d}_on"]) or "nothing"
    who = "occupied" if r["motion"] else "empty"
    kw = ig.room_power(r)
    sched = f"class running ({note})" if busy else note
    text = (
        f"{_name(rid)} is currently {who} at {r['temperature']} C, drawing {kw} kW "
        f"(on: {on}). Timetable: {sched}."
    )
    return text, {
        "room_id": rid, "name": _name(rid), "occupied": bool(r["motion"]),
        "temperature": r["temperature"], "kw_now": kw, "schedule": note,
    }


def _sync_ctx_from_history(ctx: dict, history: list[dict] | None):
    if not history:
        return
    for turn in history[-4:]:
        if turn.get("role") != "user":
            continue
        norm = _normalize(turn.get("content") or "")
        tokens = set(norm.split())
        rid = _extract_room(norm, tokens, {})
        if rid:
            ctx["room_id"] = rid
        if "what if" in norm:
            ctx["intent"] = "whatif"
            if "lab" in tokens or "labs" in tokens:
                ctx["target"] = "labs"
            elif "classroom" in tokens or "classrooms" in tokens:
                ctx["target"] = "classrooms"
            elif "all" in tokens:
                ctx["target"] = "all"
            h = _parse_hour(norm)
            if h is not None:
                ctx["hour"] = h


def answer(message: str, session_id: str = "default", history: list[dict] | None = None) -> dict:
    ctx = _SESSIONS.setdefault(
        session_id or "default",
        {"history": [], "room_id": None, "intent": None, "target": None, "hour": None},
    )
    if history and not ctx["history"]:
        _sync_ctx_from_history(ctx, history)

    norm = _normalize(message)
    tokens = set(norm.split())
    room_id = _extract_room(norm, tokens, ctx)
    hour_in_msg = _parse_hour(norm)

    data = {}
    intent = None

    # 1. What-if scenarios (explicit "what if", timed switch-off, or follow-up on previous what-if)
    has_switch_action = (
        bool(tokens & {"turn", "switch", "shut"})
        and bool(tokens & {"off", "on", "down"})
    )
    is_whatif_followup = (
        ctx.get("intent") == "whatif"
        and _has_any(tokens, norm, ("what about", "how about", "and", "labs", "classrooms", "all"))
        and (hour_in_msg is not None or _has_any(tokens, norm, ("lab", "labs", "classroom", "classrooms", "all")))
    )
    is_timed_switch = has_switch_action and (
        hour_in_msg is not None or _has_any(tokens, norm, ("lab", "labs", "classroom", "classrooms", "all"))
    ) and room_id is None

    if "what if" in norm or is_timed_switch or is_whatif_followup:
        intent = "whatif"
        target = (
            "labs" if _has_any(tokens, norm, ("lab", "labs"))
            else "classrooms" if _has_any(tokens, norm, ("classroom", "classrooms"))
            else "all" if "all" in tokens
            else ctx.get("target") or "all"
        )
        hour = hour_in_msg if hour_in_msg is not None else (ctx.get("hour") or 17)
        ctx["target"], ctx["hour"] = target, hour
        r = ig.what_if({"target": target, "off_hour": hour})
        b, n = r["baseline"], r["new"]
        data = r
        text = (
            f"If we switch off {target} at {hour}:00, daily use drops from {b['kwh']} kWh to "
            f"{n['kwh']} kWh. That saves {round(b['kwh'] - n['kwh'], 1)} kWh, "
            f"Rs {round(b['rupees'] - n['rupees'], 0):.0f} and "
            f"{round(b['co2'] - n['co2'], 1)} kg CO2 per day."
        )

    # 2. Direct device control request -> refuse safely, point to Approve flow
    elif has_switch_action:
        intent = "control"
        pending = db.q("SELECT * FROM recommendations WHERE status='pending' ORDER BY rupees DESC")
        if room_id:
            pending = [p for p in pending if p["room_id"] == room_id] or pending
        text = (
            "I cannot switch devices on or off directly; an admin must click Approve on the "
            "Recommendations page, and the server re-checks for motion first."
        )
        if pending:
            t = pending[0]
            text += (
                f" Pending recommendation for {_name(t['room_id'])}: switch {t['action']} "
                f"{t['device']} (saves {t['kwh']} kWh, Rs {t['rupees']})."
            )
            data = pending

    # 3. Wastage ranking
    elif _has_any(tokens, norm, ("wasted", "waste", "wastage", "most", "worst")):
        intent = "wastage"
        rows = db.q(
            """SELECT room_id, SUM(kwh) kwh, SUM(rupees) rupees, COUNT(*) n
               FROM recommendations GROUP BY room_id ORDER BY rupees DESC"""
        )
        if not rows:
            text = "No wastage has been detected yet."
        else:
            t = rows[0]
            text = (
                f"{_name(t['room_id'])} wasted the most: {t['n']} wastage event(s), about "
                f"{round(t['kwh'], 2)} kWh (Rs {round(t['rupees'], 2)})."
            )
            data = rows

    # 4. Open alerts
    elif _has_any(tokens, norm, ("alert", "alerts", "warning")):
        intent = "alerts"
        rows = db.q("SELECT * FROM alerts WHERE status='open' ORDER BY id DESC")
        if room_id:
            rows = [r for r in rows if r["room_id"] == room_id]
        text = (
            "No open alerts right now."
            if not rows
            else f"{len(rows)} open alert(s): " + "; ".join(r["message"] for r in rows[:3]) + "."
        )
        data = rows

    # 5. Recommendations / why-follow-up on recommendation
    elif _has_any(tokens, norm, ("recommend", "recommendation", "recommendations", "advice", "suggest")) or (
        "why" in tokens and ctx.get("intent") in ("recommend", "alerts", "wastage")
    ):
        intent = "recommend"
        rows = db.q("SELECT * FROM recommendations WHERE status='pending' ORDER BY rupees DESC")
        if room_id:
            rows = [r for r in rows if r["room_id"] == room_id]
        if not rows:
            text = "There are no pending recommendations" + (f" for {_name(room_id)}." if room_id else ".")
        else:
            t = rows[0]
            ctx["room_id"] = t["room_id"]
            text = (
                f"Top recommendation: switch {t['action']} the {t['device']} in {_name(t['room_id'])}. "
                f"Saves {t['kwh']} kWh, Rs {t['rupees']}, {t['co2']} kg CO2. {t['reason']}"
            )
            data = rows

    # 6. Confirmed savings
    elif _has_any(tokens, norm, ("save", "saved", "saving", "savings", "money", "rupees")):
        intent = "savings"
        s = db.one(
            """SELECT COALESCE(SUM(kwh),0) kwh, COALESCE(SUM(rupees),0) rupees,
                      COALESCE(SUM(co2),0) co2, COUNT(*) n FROM savings WHERE status='confirmed'"""
        )
        pending = db.one("SELECT COUNT(*) n FROM savings WHERE status='pending'")["n"]
        text = (
            f"So far {s['n']} action(s) are confirmed: {round(s['kwh'], 2)} kWh, "
            f"Rs {round(s['rupees'], 2)} and {round(s['co2'], 2)} kg CO2 saved."
        )
        if pending:
            text += f" {pending} action(s) waiting for confirmation."
        data = s

    # 7. Timetable / next class
    elif _has_any(tokens, norm, ("timetable", "schedule", "class", "classes")):
        intent = "timetable"
        if room_id:
            busy, _, note = context.room_schedule(room_id)
            state = "busy (class running or starting soon)" if busy else "free"
            text = f"{_name(room_id)} is currently {state}: {note}."
            data = {"room_id": room_id, "busy": busy, "note": note}
        else:
            items = []
            for rid in ROOMS:
                _, _, note = context.room_schedule(rid)
                items.append(f"{_name(rid)}: {note}")
            text = "Today's timetable: " + "; ".join(items) + "."
            data = {"rooms": items}

    # 8. Weather / outside temperature
    elif _has_any(tokens, norm, ("weather", "outside")):
        intent = "weather"
        outside = context.outside_temp()
        text = (
            f"Outside temperature right now is {outside} C."
            if outside is not None
            else "I do not have live outside temperature data."
        )
        data = {"outside_c": outside}

    # 9. Forecast
    elif _has_any(tokens, norm, ("forecast", "predict", "expected")):
        intent = "forecast"
        try:
            nxt = ig.forecast("main", 6)
            text = "Expected energy over the next 6 hours: " + ", ".join(f"{v} kWh" for v in nxt) + "."
            data = {"next_hours": nxt}
        except RuntimeError:
            text = "I do not have an available energy forecast integration."
            data = {"next_hours": None}

    # 9b. Equipment running hours / runtime
    elif _has_any(tokens, norm, ("runtime", "running", "hours")) and "library" not in tokens:
        intent = "runtime"
        rows = _latest_readings()
        if not rows:
            text = "No live readings yet, so running hours are 0."
        else:
            from main import _running_hours  # local import avoids circular startup import
            totals = {d: 0.0 for d in ("light", "fan", "ac")}
            for rid in ROOMS:
                h = _running_hours(rid)["total"]
                for d in totals:
                    totals[d] = round(totals[d] + h[d], 3)
            text = (
                f"Recorded equipment running hours: AC {totals['ac']} h, "
                f"Fan {totals['fan']} h, Light {totals['light']} h."
            )
            data = totals

    # 10. Occupancy list (empty / occupied rooms)
    elif _has_any(tokens, norm, ("empty", "occupied", "vacant", "motion")) and room_id is None:
        intent = "occupancy"
        rows = _latest_readings()
        if not rows:
            text = "No live readings yet."
        else:
            empty = [_name(r["room_id"]) for r in rows if not r["motion"]]
            occ = [_name(r["room_id"]) for r in rows if r["motion"]]
            text = (
                f"Occupied: {', '.join(occ) or 'none'}. "
                f"Empty: {', '.join(empty) or 'none'}."
            )
            data = {"occupied": occ, "empty": empty}

    # 11. Unsupported data (headcounts, cameras, personal data, historical bills) -> never guess
    elif tokens & {"student", "students", "people", "person", "headcount", "camera", "cameras",
                   "teacher", "faculty", "wifi", "water", "bill", "budget", "yesterday"}:
        intent = "unsupported"
        text = (
            "I do not have that data. The system only tracks live motion (occupied or empty), "
            "temperature, device states, timetable, weather, and current-session energy savings."
        )

    # 12. Specific room query (or follow-up like "And Lab 1?" / "What about its AC?")
    elif room_id is not None:
        intent = "room"
        rows_by_id = {r["room_id"]: r for r in _latest_readings()}
        text, data = _room_summary_text(room_id, rows_by_id)

    # 12. Total power / consumption / temperature / general live status
    elif _has_any(tokens, norm, ("power", "consumption", "usage", "energy", "kw", "load", "temperature", "status", "rooms")):
        intent = "power"
        rows = _latest_readings()
        if not rows:
            text = "No live readings yet."
            data = {"total_kw": 0.0}
        else:
            per_room = [(r["room_id"], ig.room_power(r), r["temperature"]) for r in rows]
            total = round(sum(kw for _, kw, _ in per_room), 2)
            breakdown = ", ".join(f"{_name(rid)}: {kw} kW ({temp} C)" for rid, kw, temp in per_room)
            text = f"Current load across {len(rows)} room(s) is {total} kW ({breakdown})."
            data = {"total_kw": total}

    # 13. Open / unknown questions -> pass full live snapshot to campus-bot, safe fallback if off/unknown
    else:
        intent = "general"
        active_history = history if history is not None else ctx["history"]
        facts = _facts()
        reply = llm.ask(message, facts, history=active_history)
        is_help = _has_any(tokens, norm, ("how", "explain", "help", "about", "system", "work", "works"))
        fallback = (
            PROJECT + " Ask me about live room power, occupancy, timetable, weather, forecast, alerts, recommendations, savings, or what-if scenarios."
            if is_help
            else "I do not have that data. I can answer about live room power, temperatures, occupancy, timetable, outside weather, forecast, alerts, recommendations, savings, and what-if scenarios."
        )
        # guard: drop cut-off answers and answers that mention no room, number or system info
        if reply and (reply[-1] not in ".!?" or not (is_help or llm._numbers(reply) or any(n in reply.lower() for n in llm._ROOM_NAMES))):
            reply = None
        ans = reply or fallback
        src = "ollama" if reply else "template"
        ctx["intent"] = intent
        ctx["history"] = (ctx["history"] + [{"role": "user", "content": message}, {"role": "assistant", "content": ans}])[-6:]
        return {"answer": ans, "data": data, "source": src, "action_cards": []}

    if room_id:
        ctx["room_id"] = room_id
    ctx["intent"] = intent
    # Pass normalized/resolved question without stale history so 1B models stay grounded on FACTS.
    clean_q = norm
    if intent == "whatif":
        clean_q = f"What if we switch off {ctx.get('target', 'all')} at {ctx.get('hour', 17)}:00?"
    elif room_id and _name(room_id).lower() not in clean_q:
        clean_q = f"{clean_q} (about {_name(room_id)})"
    reply = llm.ask(clean_q, text, history=None)
    if intent != "unsupported" and reply:
        low = reply.lower()
        bogus_refusal = (
            "no data", "do not have", "don't have", "unable to", "cannot determine",
            "no information", "not have any", "haven't collected",
            "i can't", "cannot provide", "cannot answer", "will not answer",
        )
        contradicts_alerts = intent == "alerts" and bool(data) and any(
            p in low for p in ("no open alert", "no active alert", "no alert", "0 open alert")
        )
        dropped_numbers = bool(llm._numbers(text)) and not (llm._numbers(reply) & llm._numbers(text))
        has_bullets = "\n*" in reply or "\n-" in reply or " = " in reply
        meta_or_cut = "based on" in low and "facts" in low or reply[-1] not in ".!?"
        if any(p in low for p in bogus_refusal) or contradicts_alerts or dropped_numbers or has_bullets or meta_or_cut:
            reply = None
    ans = reply or text
    src = "ollama" if reply else "template"
    ctx["history"] = (ctx["history"] + [{"role": "user", "content": message}, {"role": "assistant", "content": ans}])[-6:]
    cards = _pending_cards(room_id) if intent in ("control", "recommend", "alerts", "wastage", "room") else []
    return {"answer": ans, "data": data, "source": src, "action_cards": cards}