"""Energy calculator: device rating * hours on for each Packet Tracer room."""
from datetime import datetime, timezone

from energy._config import config


def room_power(reading: dict) -> float:
    """Instantaneous power draw in kW for a Packet Tracer room reading."""
    total_kw = sum(
        config.DEVICE_KW[dev]
        for dev in config.DEVICES
        if reading.get(f"{dev}_on")
    )
    return round(float(total_kw), 3)


def cost_and_emissions(kwh: float) -> dict:
    """Convert kWh to Rs (BESCOM tariff) and kg CO2 (CEA emission factor)."""
    energy = max(0.0, float(kwh))
    return {
        "kwh": round(energy, 3),
        "rupees": round(energy * config.TARIFF_RS_PER_KWH, 2),
        "co2": round(energy * config.CO2_KG_PER_KWH, 3),
    }


def calculate_device_energy(device: str, hours_on: float) -> dict:
    """Calculate kWh, Rs, and kg CO2 for a single device: rating (kW) * hours_on."""
    if device not in config.DEVICE_KW:
        raise ValueError(f"Unknown device {device!r}; expected one of {config.DEVICES}")
    hrs = max(0.0, float(hours_on))
    kw = config.DEVICE_KW[device]
    kwh = kw * hrs
    return {
        "device": device,
        "kw": kw,
        "hours_on": round(hrs, 3),
        **cost_and_emissions(kwh),
    }


def calculate_room_energy(room_id: int, hours_on: dict[str, float]) -> dict:
    """Calculate energy, BESCOM cost, and CEA CO2 for a single Packet Tracer room."""
    if room_id not in config.ROOMS:
        raise ValueError(f"Unknown room_id {room_id!r}; expected one of {list(config.ROOMS)}")
    meta = config.ROOMS[room_id]
    devices = {
        dev: calculate_device_energy(dev, hours_on.get(dev, 0.0))
        for dev in config.DEVICES
    }
    total_kwh = sum(d["kwh"] for d in devices.values())
    return {
        "room_id": room_id,
        "room_name": meta["name"],
        "room_type": meta["type"],
        "devices": devices,
        **cost_and_emissions(total_kwh),
    }


def calculate_campus_energy(room_hours: dict[int, dict[str, float]]) -> dict:
    """Aggregate device rating * hours_on across all Packet Tracer rooms (1-5)."""
    rooms = [
        calculate_room_energy(rid, room_hours.get(rid, {}))
        for rid in config.ROOMS
    ]
    total_kwh = sum(r["kwh"] for r in rooms)
    return {
        "rooms": rooms,
        "tariff_rs_per_kwh": config.TARIFF_RS_PER_KWH,
        "co2_kg_per_kwh": config.CO2_KG_PER_KWH,
        **cost_and_emissions(total_kwh),
    }


def _parse_ts(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def energy_from_readings(readings: list[dict], max_gap_seconds: float = 300.0) -> dict:
    """Compute per-room device hours_on and energy from chronological Packet Tracer readings."""
    by_room: dict[int, list[dict]] = {rid: [] for rid in config.ROOMS}
    for r in readings:
        rid = int(r["room_id"])
        if rid in by_room:
            by_room[rid].append(r)

    room_hours: dict[int, dict[str, float]] = {}
    for rid, rows in by_room.items():
        secs = {dev: 0.0 for dev in config.DEVICES}
        rows_sorted = sorted(
            rows,
            key=lambda x: str(x.get("received_at") or x.get("timestamp") or ""),
        )
        for i in range(len(rows_sorted) - 1):
            t1 = rows_sorted[i].get("received_at") or rows_sorted[i].get("timestamp")
            t2 = rows_sorted[i + 1].get("received_at") or rows_sorted[i + 1].get("timestamp")
            if not t1 or not t2:
                continue
            dt = max(0.0, min((_parse_ts(t2) - _parse_ts(t1)).total_seconds(), max_gap_seconds))
            for dev in config.DEVICES:
                if rows_sorted[i].get(f"{dev}_on"):
                    secs[dev] += dt
        room_hours[rid] = {dev: secs[dev] / 3600.0 for dev in config.DEVICES}

    return calculate_campus_energy(room_hours)
