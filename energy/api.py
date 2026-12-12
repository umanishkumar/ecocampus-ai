"""Person 4 energy API matching docs/CONTRACT.md:
- room_power(reading) -> kW
- what_if(scenario) -> {"baseline": {...}, "new": {...}}
"""
from energy._config import config
from energy.calculator import room_power as _calc_room_power

DAY_START_HOUR = 9
DAY_END_HOUR = 21


def room_power(reading: dict) -> float:
    """Return instantaneous room load in kW from device ratings in backend/config.py."""
    return _calc_room_power(reading)


def _pack(kwh: float) -> dict:
    energy = round(max(0.0, float(kwh)), 2)
    return {
        "kwh": energy,
        "rupees": round(energy * config.TARIFF_RS_PER_KWH, 2),
        "co2": round(energy * config.CO2_KG_PER_KWH, 2),
    }


def _ac_multiplier(ac_temp_c: float | None) -> float:
    if ac_temp_c is None:
        return 1.0
    delta = float(ac_temp_c) - config.DEFAULT_AC_SETPOINT_C
    # ~6% AC power reduction per 1 C raised above baseline setpoint (clamped safely)
    return max(0.5, min(1.3, 1.0 - config.AC_SAVING_PER_DEGREE_C * delta))


def what_if(scenario: dict) -> dict:
    """Compare daily energy, BESCOM Rs, and CEA CO2 for a policy change.

    Supported inputs in `scenario`:
      - target: "labs" | "classrooms" | "library" | "all" (default "all")
      - off_hour: integer hour 0-24 when target rooms are switched off
                  (defaults to 17, or 21 if only ac_temp_c is supplied)
      - ac_temp_c / ac_setpoint: optional AC temperature setpoint in C (e.g. 25)
    """
    target = str(scenario.get("target") or "all").lower()
    wanted_type = {
        "labs": "lab",
        "classrooms": "classroom",
        "library": "library",
    }.get(target)
    room_count = sum(
        1 for meta in config.ROOMS.values()
        if wanted_type is None or meta["type"] == wanted_type
    )

    ac_temp = scenario.get("ac_temp_c", scenario.get("ac_setpoint"))
    ac_temp_val = float(ac_temp) if ac_temp is not None else None

    if "off_hour" in scenario and scenario["off_hour"] is not None:
        off_hour = int(scenario["off_hour"])
    elif ac_temp_val is not None:
        off_hour = DAY_END_HOUR
    else:
        off_hour = 17

    base_hours = max(0, DAY_END_HOUR - DAY_START_HOUR)
    new_hours = max(0, min(off_hour, DAY_END_HOUR) - DAY_START_HOUR)

    base_room_kw = sum(config.DEVICE_KW.values())
    new_ac_kw = config.DEVICE_KW["ac"] * _ac_multiplier(ac_temp_val)
    new_room_kw = config.DEVICE_KW["light"] + config.DEVICE_KW["fan"] + new_ac_kw

    base_kwh = room_count * base_room_kw * base_hours
    new_kwh = room_count * new_room_kw * new_hours

    baseline = _pack(base_kwh)
    new = _pack(new_kwh)
    return {
        "baseline": baseline,
        "new": new,
        "savings": {
            "kwh": round(baseline["kwh"] - new["kwh"], 2),
            "rupees": round(baseline["rupees"] - new["rupees"], 2),
            "co2": round(baseline["co2"] - new["co2"], 2),
        },
        "rooms": room_count,
        "tariff_rs_per_kwh": config.TARIFF_RS_PER_KWH,
        "co2_kg_per_kwh": config.CO2_KG_PER_KWH,
        "scenario": {
            "target": target,
            "off_hour": off_hour,
            "ac_temp_c": ac_temp_val,
        },
    }
