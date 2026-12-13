
from gpio import *
from time import *
from realhttp import RealHTTPClient

MOTION = 5
TEMP = 4
LIGHT = 1
FAN = 2
AC = 3

CLASSROOM_ID = "C101"  # Accepts C101, C102, C103, C104, LAB01, LIB01, or A..F
BACKEND_URL = "http://192.168.1.4:8000/packet-tracer/reading"
TEMP_THRESHOLD = 350

states = {"light": False, "fan": False, "ac": False}
overrides = {"light": None, "fan": None, "ac": None}
last_written = {"light": None, "fan": None, "ac": None}
client = RealHTTPClient()


def apply_pin(device, pin, target_on):
    if last_written[device] is None or last_written[device] != target_on:
        digitalWrite(pin, HIGH if target_on else LOW)
        last_written[device] = target_on
    states[device] = target_on


def response_received(status, data):
    text = str(data).strip()
    print("Backend response:", status, text)
    for device in ("light", "fan", "ac"):
        prefix = device.upper()
        if prefix + "_OFF" in text:
            overrides[device] = False
        elif prefix + "_ON" in text:
            overrides[device] = True
        elif prefix + "_AUTO" in text:
            overrides[device] = None


client.onDone(response_received)


def main():
    pinMode(MOTION, IN)
    pinMode(LIGHT, OUT)
    pinMode(FAN, OUT)
    pinMode(AC, OUT)

    pin_map = {"light": LIGHT, "fan": FAN, "ac": AC}
    prev_occupied = None
    seconds = 0

    while True:
        motion = digitalRead(MOTION)
        temperature = analogRead(TEMP)
        occupied = motion > 0

        if prev_occupied is not None and occupied != prev_occupied:
            overrides["light"] = None
            overrides["fan"] = None
            overrides["ac"] = None
        prev_occupied = occupied

        auto_states = {
            "light": occupied,
            "fan": occupied,
            "ac": occupied and (temperature > TEMP_THRESHOLD),
        }

        for device, pin in pin_map.items():
            target = overrides[device] if overrides[device] is not None else auto_states[device]
            apply_pin(device, pin, target)

        if seconds % 5 == 0:
            payload = (
                '{"classroom":"%s","motion":%d,"temperature":%d,'
                '"occupied":%d,"light_on":%d,"fan_on":%d,"ac_on":%d}'
            ) % (
                CLASSROOM_ID,
                motion,
                temperature,
                int(occupied),
                int(states["light"]),
                int(states["fan"]),
                int(states["ac"]),
            )
            client.post(BACKEND_URL, payload)

        seconds += 1
        sleep(1)


if __name__ == "__main__":
    main()
