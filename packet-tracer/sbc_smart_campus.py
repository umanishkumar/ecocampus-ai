from gpio import *
from time import *
from realhttp import RealHTTPClient

MOTION = 5
TEMP = 4
LIGHT = 1
FAN = 2
AC = 3

CLASSROOM_ID = "A"
BACKEND_URL = "http://REPLACE_WITH_HOST_LAN_IP:8000/packet-tracer/reading"
TEMP_THRESHOLD = 350

states = {"light": False, "fan": False, "ac": False}
forced_off = {"light": False, "fan": False, "ac": False}
client = RealHTTPClient()


def response_received(status, data):
    text = str(data).strip()
    print("Backend response:", status, text)
    for device in ("light", "fan", "ac"):
        if device.upper() + "_OFF" in text:
            forced_off[device] = True
        elif device.upper() + "_AUTO" in text:
            forced_off[device] = False


client.onDone(response_received)


def main():
    pinMode(MOTION, IN)
    pinMode(LIGHT, OUT)
    pinMode(FAN, OUT)
    pinMode(AC, OUT)

    seconds = 0
    while True:
        motion = digitalRead(MOTION)
        temperature = analogRead(TEMP)
        occupied = motion > 0

        if occupied:
            forced_off["light"] = False
            forced_off["fan"] = False
            forced_off["ac"] = False
            states["light"] = True
            states["fan"] = True
            states["ac"] = temperature > TEMP_THRESHOLD

        for device in ("light", "fan", "ac"):
            if forced_off[device]:
                states[device] = False

        digitalWrite(LIGHT, HIGH if states["light"] else LOW)
        digitalWrite(FAN, HIGH if states["fan"] else LOW)
        digitalWrite(AC, HIGH if states["ac"] else LOW)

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
