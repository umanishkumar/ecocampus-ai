"""Schedule optimizer: spread out heavy lab loads and merge small classes.

Reads timetable data from backend/data/timetable.csv and room/tariff/CO2
constants from backend/config.py.
"""
from energy._config import config, load_csv
from energy.calculator import cost_and_emissions

# Default headcount estimates for demo timetable subjects when caller does not supply sizes
DEFAULT_CLASS_SIZES = {
    "Maths": 26,
    "DSA": 28,
    "Networks": 25,
    "AI": 22,
}

DAY_MIN_HOUR = 9
DAY_MAX_HOUR = 18


def _to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return max(a_start, b_start) < min(a_end, b_end)


def _overlap_hours(a_start: int, a_end: int, b_start: int, b_end: int) -> float:
    mins = max(0, min(a_end, b_end) - max(a_start, b_start))
    return mins / 60.0


def _day_rows(day: str, schedule_rows: list[dict] | None = None) -> list[dict]:
    rows = schedule_rows if schedule_rows is not None else load_csv("timetable.csv")
    out = []
    for r in rows:
        if r["day"].lower() != day.lower():
            continue
        out.append({
            "day": r["day"],
            "room_id": int(r["room_id"]),
            "start": r["start"],
            "end": r["end"],
            "start_min": _to_min(r["start"]),
            "end_min": _to_min(r["end"]),
            "subject": r["subject"],
        })
    out.sort(key=lambda x: (x["start_min"], x["room_id"]))
    return out


def _peak_lab_kw(sessions: list[dict], lab_kw: float) -> float:
    if not sessions:
        return 0.0
    events = []
    for s in sessions:
        events.append((s["start_min"], 1))
        events.append((s["end_min"], -1))
    events.sort(key=lambda e: (e[0], e[1]))
    cur = peak = 0
    for _, delta in events:
        cur += delta
        peak = max(peak, cur)
    return round(peak * lab_kw, 3)


def spread_heavy_loads(day: str = "Mon", schedule_rows: list[dict] | None = None) -> dict:
    """Shift overlapping heavy lab sessions into free daytime slots to cut peak kW."""
    lab_ids = {rid for rid, meta in config.ROOMS.items() if meta["type"] == "lab"}
    lab_kw = round(sum(config.DEVICE_KW.values()), 3)
    sessions = [dict(r) for r in _day_rows(day, schedule_rows) if r["room_id"] in lab_ids]
    before_peak = _peak_lab_kw(sessions, lab_kw)

    moves = []
    # Check sessions in chronological order; if a session overlaps an earlier lab session, shift it
    placed: list[dict] = []
    for s in sessions:
        conflict = any(_overlaps(s["start_min"], s["end_min"], p["start_min"], p["end_min"]) for p in placed)
        if not conflict:
            placed.append(s)
            continue

        dur = s["end_min"] - s["start_min"]
        room_busy = [p for p in sessions if p is not s and p["room_id"] == s["room_id"]]
        best_start = None
        for cand_hr in range(DAY_MIN_HOUR, DAY_MAX_HOUR):
            c_start = cand_hr * 60
            c_end = c_start + dur
            if c_end > DAY_MAX_HOUR * 60:
                break
            if any(_overlaps(c_start, c_end, b["start_min"], b["end_min"]) for b in room_busy):
                continue
            if not any(_overlaps(c_start, c_end, p["start_min"], p["end_min"]) for p in placed):
                best_start = c_start
                break

        if best_start is not None and best_start != s["start_min"]:
            old_slot = f"{s['start']}-{s['end']}"
            new_start, new_end = _to_hhmm(best_start), _to_hhmm(best_start + dur)
            s["start_min"] = best_start
            s["end_min"] = best_start + dur
            s["start"] = new_start
            s["end"] = new_end
            rname = config.ROOMS[s["room_id"]]["name"]
            moves.append({
                "day": s["day"],
                "room_id": s["room_id"],
                "room_name": rname,
                "subject": s["subject"],
                "from_slot": old_slot,
                "to_slot": f"{new_start}-{new_end}",
                "reason": (
                    f"Avoid simultaneous lab peak with another lab during {old_slot}; "
                    f"reduces peak lab demand by {lab_kw} kW."
                ),
            })
        placed.append(s)

    after_peak = _peak_lab_kw(placed, lab_kw)
    reduction_kw = round(max(0.0, before_peak - after_peak), 3)
    pct = round((reduction_kw / before_peak) * 100, 1) if before_peak > 0 else 0.0
    return {
        "day": day,
        "before_peak_kw": before_peak,
        "after_peak_kw": after_peak,
        "peak_reduction_kw": reduction_kw,
        "peak_reduction_pct": pct,
        "moves": moves,
    }


def merge_small_classes(
    day: str = "Mon",
    class_sizes: dict[str, int] | None = None,
    schedule_rows: list[dict] | None = None,
) -> dict:
    """Merge overlapping small classes and consolidate isolated rooms to save energy."""
    sizes = {**DEFAULT_CLASS_SIZES, **(class_sizes or {})}
    classroom_ids = sorted(rid for rid, meta in config.ROOMS.items() if meta["type"] == "classroom")
    room_kw = round(sum(config.DEVICE_KW.values()), 3)
    sessions = [dict(r) for r in _day_rows(day, schedule_rows) if r["room_id"] in classroom_ids]
    for s in sessions:
        s["students"] = int(sizes.get(s["subject"], 25))

    merges = []
    consolidations = []
    saved_hours = 0.0
    merged_subjects: set[tuple[int, str, str]] = set()

    # 1. Merge overlapping small classes across classrooms when combined headcount fits one room
    for i in range(len(sessions)):
        for j in range(i + 1, len(sessions)):
            a, b = sessions[i], sessions[j]
            if a["room_id"] == b["room_id"]:
                continue
            ov_hrs = _overlap_hours(a["start_min"], a["end_min"], b["start_min"], b["end_min"])
            if ov_hrs <= 0:
                continue
            target_room = min(a["room_id"], b["room_id"])
            cap = config.ROOM_CAPACITY.get(target_room, 60)
            combined = a["students"] + b["students"]
            if combined <= cap:
                source = b if target_room == a["room_id"] else a
                host = a if target_room == a["room_id"] else b
                saved_hours += ov_hrs
                merged_subjects.add((source["room_id"], source["subject"], source["start"]))
                r_host = config.ROOMS[host["room_id"]]["name"]
                r_src = config.ROOMS[source["room_id"]]["name"]
                merges.append({
                    "day": day,
                    "from_room_id": source["room_id"],
                    "from_room": r_src,
                    "to_room_id": host["room_id"],
                    "to_room": r_host,
                    "subjects": [host["subject"], source["subject"]],
                    "combined_students": combined,
                    "room_capacity": cap,
                    "overlap_hours": round(ov_hrs, 2),
                    "saved_kwh": round(ov_hrs * room_kw, 3),
                    "reason": (
                        f"Merge {source['subject']} ({source['students']}) into {r_host} with "
                        f"{host['subject']} ({host['students']}) during overlap ({combined}/{cap} seats)."
                    ),
                })

    # 2. Consolidate non-overlapping secondary classroom sessions into primary classroom when free
    if classroom_ids:
        primary_id = classroom_ids[0]
        primary_sessions = [s for s in sessions if s["room_id"] == primary_id]
        for s in sessions:
            if s["room_id"] == primary_id:
                continue
            if (s["room_id"], s["subject"], s["start"]) in merged_subjects:
                continue
            cap = config.ROOM_CAPACITY.get(primary_id, 60)
            if s["students"] > cap:
                continue
            free_in_primary = not any(
                _overlaps(s["start_min"], s["end_min"], p["start_min"], p["end_min"])
                for p in primary_sessions
            )
            if free_in_primary:
                # Moving an isolated 1h slot avoids pre-cool / idle tail (~0.5h) in secondary room
                tail_hrs = 0.5
                saved_hours += tail_hrs
                primary_sessions.append(dict(s, room_id=primary_id))
                r_primary = config.ROOMS[primary_id]["name"]
                r_src = config.ROOMS[s["room_id"]]["name"]
                consolidations.append({
                    "day": day,
                    "from_room_id": s["room_id"],
                    "from_room": r_src,
                    "to_room_id": primary_id,
                    "to_room": r_primary,
                    "subject": s["subject"],
                    "slot": f"{s['start']}-{s['end']}",
                    "saved_kwh": round(tail_hrs * room_kw, 3),
                    "reason": (
                        f"Move {s['subject']} ({s['start']}-{s['end']}) from {r_src} to {r_primary} "
                        f"so {r_src} stays powered off in the afternoon."
                    ),
                })

    savings = cost_and_emissions(saved_hours * room_kw)
    return {
        "day": day,
        "saved_room_hours": round(saved_hours, 2),
        **savings,
        "merges": merges,
        "consolidations": consolidations,
    }


def optimize_schedule(
    day: str = "Mon",
    class_sizes: dict[str, int] | None = None,
    schedule_rows: list[dict] | None = None,
) -> dict:
    """Run both heavy-load spreading and small-class merging for a campus day."""
    heavy = spread_heavy_loads(day=day, schedule_rows=schedule_rows)
    merging = merge_small_classes(day=day, class_sizes=class_sizes, schedule_rows=schedule_rows)
    return {
        "day": day,
        "heavy_load_spreading": heavy,
        "class_merging": merging,
        "summary": {
            "peak_reduction_kw": heavy["peak_reduction_kw"],
            "peak_reduction_pct": heavy["peak_reduction_pct"],
            "kwh_saved": merging["kwh"],
            "rupees_saved": merging["rupees"],
            "co2_saved": merging["co2"],
        },
        "tariff_rs_per_kwh": config.TARIFF_RS_PER_KWH,
        "co2_kg_per_kwh": config.CO2_KG_PER_KWH,
    }
