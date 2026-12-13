"""Shared constants. Change numbers here, not all over the code."""

ROOMS = {
    1: {"name": "Lab 1", "code": "LAB01", "type": "lab"},
    2: {"name": "Lab 2", "code": "C102", "type": "lab"},
    3: {"name": "Classroom 1", "code": "C101", "type": "classroom"},
    4: {"name": "Classroom 2", "code": "C103", "type": "classroom"},
    5: {"name": "Classroom 4", "code": "C104", "type": "classroom"},
    6: {"name": "Library", "code": "LIB01", "type": "library"},
}

ROOM_CODE_TO_ID = {
    "LAB01": 1, "A": 1, "1": 1,
    "C102": 2,  "B": 2, "2": 2,
    "C101": 3,  "C": 3, "3": 3,
    "C103": 4,  "D": 4, "4": 4,
    "C104": 5,  "E": 5, "5": 5,
    "LIB01": 6, "F": 6, "6": 6,
}


def resolve_room_id(room: int | str) -> int | None:
    """Resolve an integer room_id or string code (e.g. 'C101', 'LAB01', 'A') to int room_id."""
    if isinstance(room, bool):
        return None
    if isinstance(room, int):
        return room if room in ROOMS else None
    key = str(room).strip().upper()
    return ROOM_CODE_TO_ID.get(key)


def room_code(room_id: int) -> str:
    return ROOMS.get(room_id, {}).get("code", f"ROOM_{room_id}")

DEVICES = ("light", "fan", "ac")

# Typical power draw in kW (Person 4 can replace room_power with real numbers)
DEVICE_KW = {"light": 0.06, "fan": 0.075, "ac": 1.5}

TARIFF_RS_PER_KWH = 8.0      # Rs per kWh
CO2_KG_PER_KWH = 0.82        # kg CO2 per kWh (India grid average, approximate)
DEFAULT_AC_SETPOINT_C = 22.0 # baseline AC setpoint (Person 4 what-if)
AC_SAVING_PER_DEGREE_C = 0.06  # ~6% AC power reduction per 1 C raised
ROOM_CAPACITY = {1: 42, 2: 40, 3: 50, 4: 35, 5: 45, 6: 20}  # seat capacities (energy/optimizer.py)

LIVE_TIMEOUT_SECONDS = 30    # no reading/poll for this long -> Packet Tracer "offline"
MAX_READING_AGE_SECONDS = 30 # refuse approval/delivery if latest reading is older than this
COMMAND_TTL_SECONDS = 60     # expire queued commands if not collected within this many seconds

# Replay: how many data steps (1 step = 1 hour of history data) play per real second at 1x
REPLAY_STEPS_PER_SECOND = 1.0
REPLAY_WINDOW = 48
