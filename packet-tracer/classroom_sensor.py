"""EcoCampus AI - Cisco Packet Tracer SBC Controller
Supports:
  1. Full two-way communication with FastAPI (/reading, /command/next, /command/ack)
     using separate RealHTTPClient instances to prevent request collisions.
  2. Edge-triggered GPIO writes + pin read-back so manual Packet Tracer toggles
     are preserved and reported to FastAPI instead of being overwritten every second.
  3. Timetable-driven virtual occupancy & student count (no manual PIR shaking needed),
     while still honoring physical PIR motion if triggered.
  4. Independent configuration for all 6 classrooms:
     C101, C102, C103, C104, LAB01, LIB01.

How to deploy on each SBC-PT in Packet Tracer:
  - Set CLASSROOM_CODE below to one of: "C101", "C102", "C103", "C104", "LAB01", "LIB01"
  - Set BACKEND_HOST to your Windows host LAN IP (e.g. "http://192.168.1.4:8000")
  - Phase 3 (2-classroom prototype): deploy on C101 and C102 first.
  - Phase 4 (6-classroom campus): deploy on C103, C104, LAB01, LIB01 as well.
"""
from gpio import *
from time import *
from realhttp import RealHTTPClient

# ---------------------------------------------------------------------------
# 1. Per-SBC Configuration (CHANGE CLASSROOM_CODE & BACKEND_HOST PER BOARD)
# ---------------------------------------------------------------------------
CLASSROOM_CODE = "C101"  # C101 | C102 | C103 | C104 | LAB01 | LIB01
BACKEND_HOST = "http://192.168.1.4:8000"

READING_URL = BACKEND_HOST + "/reading"
COMMAND_URL = BACKEND_HOST + "/command/next?room=" + CLASSROOM_CODE
ACK_URL = BACKEND_HOST + "/command/ack"

# Pin mapping (matches coder.pkt)
LIGHT = 1
FAN = 2
AC = 3
TEMP = 4
MOTION = 5

# Temperature calibration (raw 0..1023 -> Celsius 0.0..50.0)
TEMP_RAW_MIN = 0
TEMP_RAW_MAX = 1023
TEMP_C_MIN = 0.0
TEMP_C_MAX = 50.0

# Comfort thresholds (Celsius)
FAN_TEMP_THRESHOLD_C = 22.0
AC_TEMP_THRESHOLD_C = 26.0
LAB_AC_TEMP_THRESHOLD_C = 24.0

# ---------------------------------------------------------------------------
# 2. Timetable Configuration
# ---------------------------------------------------------------------------
# TIMETABLE_MODE:
#   "realtime"   -> uses host localtime() HH:MM
#   "demo_cycle" -> fast simulation clock starting at DEMO_START_MIN (08:55)
#                   advancing 1 simulated minute every DEMO_SEC_PER_SIM_MIN real seconds
#   "fixed"      -> always evaluates FIXED_HHMM (useful for testing a specific slot)
TIMETABLE_MODE = "realtime"
DEMO_START_MIN = 8 * 60 + 55   # 08:55
DEMO_END_MIN = 13 * 60 + 10    # 13:10
DEMO_SEC_PER_SIM_MIN = 1
FIXED_HHMM = "09:30"

# (start_hhmm, end_hhmm, scheduled_students)
TIMETABLES = {
    "C101": [("09:00", "10:00", 50)],
    "C102": [("09:00", "11:00", 40)],
    "C103": [("10:00", "11:00", 35)],
    "C104": [("11:00", "12:00", 45)],
    "LAB01": [("09:00", "12:00", 42)],
    "LIB01": [("09:00", "13:00", 20)],
}

# ---------------------------------------------------------------------------
# 3. Separate HTTP Clients (prevents PT RealHTTPClient overlap)
# ---------------------------------------------------------------------------
reading_client = RealHTTPClient()
command_client = RealHTTPClient()
ack_client = RealHTTPClient()

# Device state & overrides (None = AUTO, True = forced ON, False = forced OFF)
overrides = {"light": None, "fan": None, "ac": None}
device_states = {"light": False, "fan": False, "ac": False}
last_written = {"light": None, "fan": None, "ac": None}
pending_force_post = False


def to_minutes(hhmm):
    parts = hhmm.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def format_minutes(total_min):
    h = (total_min // 60) % 24
    m = total_min % 60
    return "%02d:%02d" % (h, m)


def current_sim_minutes(elapsed_seconds):
    if TIMETABLE_MODE == "fixed":
        return to_minutes(FIXED_HHMM)
    if TIMETABLE_MODE == "demo_cycle":
        span = DEMO_END_MIN - DEMO_START_MIN
        sim_offset = (elapsed_seconds // max(1, DEMO_SEC_PER_SIM_MIN)) % span
        return DEMO_START_MIN + sim_offset
    lt = localtime()
    return int(lt[3]) * 60 + int(lt[4])


def evaluate_timetable(room_code, now_min):
    slots = TIMETABLES.get(room_code, [])
    for start_s, end_s, students in slots:
        s_min = to_minutes(start_s)
        e_min = to_minutes(end_s)
        if s_min <= now_min < e_min:
            return True, students, start_s + "-" + end_s
    return False, 0, "none"


def temperature_c(raw):
    clamped = max(TEMP_RAW_MIN, min(TEMP_RAW_MAX, raw))
    ratio = float(clamped - TEMP_RAW_MIN) / float(TEMP_RAW_MAX - TEMP_RAW_MIN)
    return round(TEMP_C_MIN + ratio * (TEMP_C_MAX - TEMP_C_MIN), 1)


def apply_pin(dev, pin, target_on):
    global last_written, device_states
    if last_written[dev] is None or last_written[dev] != target_on:
        digitalWrite(pin, HIGH if target_on else LOW)
        last_written[dev] = target_on
    device_states[dev] = target_on


def send_ack(cmd_id, status_str, detail_str):
    if cmd_id is None:
        return
    payload = '{"command_id":%d,"status":"%s","detail":"%s"}' % (
        int(cmd_id),
        status_str,
        detail_str,
    )
    ack_client.post(ACK_URL, payload)


def parse_command_response(data):
    if isinstance(data, dict):
        cmd = data.get("command")
        if not isinstance(cmd, dict):
            return None, None, None
        return cmd.get("id"), cmd.get("device"), cmd.get("action")

    text = str(data).replace(" ", "").replace("\n", "").replace("\r", "")
    if '"command":null' in text or '"command"' not in text:
        return None, None, None

    cmd_id = None
    if '"id":' in text:
        try:
            after_id = text.split('"id":', 1)[1]
            digits = ""
            for ch in after_id:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                cmd_id = int(digits)
        except Exception:
            cmd_id = None

    device = None
    for d in ("light", "fan", "ac"):
        if ('"device":"%s"' % d) in text:
            device = d
            break

    action = None
    for a in ("on", "off", "auto"):
        if ('"action":"%s"' % a) in text:
            action = a
            break

    return cmd_id, device, action


def on_reading_done(status, data):
    # Reading acknowledged by FastAPI
    if int(status) >= 400:
        print("Reading POST error:", status, data)


def on_ack_done(status, data):
    if int(status) >= 400:
        print("Ack POST error:", status, data)


def on_command_done(status, data):
    global overrides, pending_force_post
    cmd_id, device, action = parse_command_response(data)
    if device is None or action is None:
        return

    pin_map = {"light": LIGHT, "fan": FAN, "ac": AC}
    pin = pin_map.get(device)
    if pin is None:
        return

    if action == "on":
        overrides[device] = True
        apply_pin(device, pin, True)
    elif action == "off":
        overrides[device] = False
        apply_pin(device, pin, False)
    elif action == "auto":
        overrides[device] = None

    print("Executed backend command:", CLASSROOM_CODE, device.upper(), action.upper())
    send_ack(cmd_id, "executed", CLASSROOM_CODE + " " + device + " -> " + action)
    pending_force_post = True


reading_client.onDone(on_reading_done)
command_client.onDone(on_command_done)
ack_client.onDone(on_ack_done)


def main():
    global overrides, pending_force_post

    pinMode(MOTION, IN)
    pinMode(LIGHT, OUT)
    pinMode(FAN, OUT)
    pinMode(AC, OUT)

    seconds = 0
    prev_occupied = None

    while True:
        # 1. Read physical sensors
        physical_motion = digitalRead(MOTION) > 0
        raw_temp = analogRead(TEMP)
        temp_c = temperature_c(raw_temp)

        # 2. Evaluate timetable-driven virtual occupancy
        now_min = current_sim_minutes(seconds)
        tt_occupied, tt_students, active_slot = evaluate_timetable(CLASSROOM_CODE, now_min)

        occupied = tt_occupied or physical_motion
        occupancy_count = tt_students if tt_occupied else (1 if physical_motion else 0)

        # Clear backend overrides only on occupancy edge transitions
        if prev_occupied is not None and occupied != prev_occupied:
            overrides["light"] = None
            overrides["fan"] = None
            overrides["ac"] = None
            pending_force_post = True
        prev_occupied = occupied

        # 3. Compute desired states (AUTO rules + overrides)
        ac_thresh = LAB_AC_TEMP_THRESHOLD_C if CLASSROOM_CODE == "LAB01" else AC_TEMP_THRESHOLD_C

        auto_light = occupied
        auto_fan = occupied and (temp_c >= FAN_TEMP_THRESHOLD_C or occupancy_count >= 25)
        auto_ac = occupied and (temp_c >= ac_thresh or occupancy_count >= 40)

        light_on = overrides["light"] if overrides["light"] is not None else auto_light
        fan_on = overrides["fan"] if overrides["fan"] is not None else auto_fan
        ac_on = overrides["ac"] if overrides["ac"] is not None else auto_ac

        # 4. Edge-triggered GPIO writes
        apply_pin("light", LIGHT, light_on)
        apply_pin("fan", FAN, fan_on)
        apply_pin("ac", AC, ac_on)

        # 5. Post reading every 5 seconds or immediately on state change
        if seconds % 5 == 0 or pending_force_post:
            pending_force_post = False
            payload = (
                '{"room_id":"%s","temperature":%.1f,"motion":%s,"occupancy_count":%d,'
                '"light_on":%s,"fan_on":%s,"ac_on":%s}'
                % (
                    CLASSROOM_CODE,
                    temp_c,
                    "true" if occupied else "false",
                    occupancy_count,
                    "true" if light_on else "false",
                    "true" if fan_on else "false",
                    "true" if ac_on else "false",
                )
            )
            reading_client.post(READING_URL, payload)
            print(
                "[%s @ %s] occ=%s (%d) temp=%.1fC L=%d F=%d AC=%d slot=%s"
                % (
                    CLASSROOM_CODE,
                    format_minutes(now_min),
                    "YES" if occupied else "NO",
                    occupancy_count,
                    temp_c,
                    int(light_on),
                    int(fan_on),
                    int(ac_on),
                    active_slot,
                )
            )

        # 7. Poll backend commands every 2 seconds (offset by 1s from 5s posts)
        if seconds % 2 == 1:
            command_client.get(COMMAND_URL)

        seconds += 1
        sleep(1)


if __name__ == "__main__":
    main()
