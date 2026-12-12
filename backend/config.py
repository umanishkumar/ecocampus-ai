"""Shared constants. Change numbers here, not all over the code."""

ROOMS = {
    1: {"name": "Lab 1", "type": "lab"},
    2: {"name": "Lab 2", "type": "lab"},
    3: {"name": "Classroom 1", "type": "classroom"},
    4: {"name": "Classroom 2", "type": "classroom"},
    5: {"name": "Library", "type": "library"},
}

DEVICES = ("light", "fan", "ac")

# Typical power draw in kW (Person 4 can replace room_power with real numbers)
DEVICE_KW = {"light": 0.06, "fan": 0.075, "ac": 1.5}

TARIFF_RS_PER_KWH = 8.0      # Rs per kWh
CO2_KG_PER_KWH = 0.82        # kg CO2 per kWh (India grid average, approximate)
DEFAULT_AC_SETPOINT_C = 22.0 # baseline AC setpoint (Person 4 what-if)
AC_SAVING_PER_DEGREE_C = 0.06  # ~6% AC power reduction per 1 C raised
ROOM_CAPACITY = {1: 40, 2: 40, 3: 60, 4: 60, 5: 80}  # seat capacities (energy/optimizer.py)

LIVE_TIMEOUT_SECONDS = 30    # no reading/poll for this long -> Packet Tracer "offline"
MAX_READING_AGE_SECONDS = 30 # refuse approval/delivery if latest reading is older than this
COMMAND_TTL_SECONDS = 60     # expire queued commands if not collected within this many seconds

# Replay: how many data steps (1 step = 1 hour of history data) play per real second at 1x
REPLAY_STEPS_PER_SECOND = 1.0
REPLAY_WINDOW = 48
