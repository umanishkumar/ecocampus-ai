from gpio import *
from time import *
from realhttp import RealHTTPClient


ROOM_ID = 3
BACKEND_HOST = "http://192.168.1.4:8000"
READING_URL = BACKEND_HOST + "/reading"
COMMAND_URL = BACKEND_HOST + "/command/next?room=" + str(ROOM_ID)

MOTION = 5
TEMP = 4
LIGHT = 1
FAN = 2
AC = 3

# Calibrate these raw limits against the actual Packet Tracer temperature sensor.
TEMP_RAW_MIN = 0
TEMP_RAW_MAX = 1023
TEMP_C_MIN = 0.0
TEMP_C_MAX = 50.0

client = RealHTTPClient()
ac_override = None
light_override = None
fan_override = None


def temperature_c(raw):
    clamped = max(TEMP_RAW_MIN, min(TEMP_RAW_MAX, raw))
    ratio = float(clamped - TEMP_RAW_MIN) / float(TEMP_RAW_MAX - TEMP_RAW_MIN)
    value = TEMP_C_MIN + ratio * (TEMP_C_MAX - TEMP_C_MIN)
    return round(value, 1)


def response_received(status, data):
    global ac_override, light_override, fan_override

    print("Backend response:", data)

    if isinstance(data, dict):
        command = data.get("command")
        if not isinstance(command, dict):
            return
        device = command.get("device")
        action = command.get("action")
    else:
        text = str(data).replace(" ", "").replace("\n", "")
        if '"command"' not in text:
            return
        if '"command":null' in text:
            return
        compact = text
        device = None
        action = None
        if '"device":"ac"' in compact:
            device = "ac"
        elif '"device":"light"' in compact:
            device = "light"
        elif '"device":"fan"' in compact:
            device = "fan"
        if '"action":"off"' in compact:
            action = "off"
        elif '"action":"on"' in compact:
            action = "on"

    if device == "ac":
        if action == "off":
            ac_override = False
            digitalWrite(AC, LOW)
            print("Backend command: AC OFF")
        elif action == "on":
            ac_override = True
            digitalWrite(AC, HIGH)
            print("Backend command: AC ON")

    if device == "light":
        if action == "off":
            light_override = False
            digitalWrite(LIGHT, LOW)
        elif action == "on":
            light_override = True
            digitalWrite(LIGHT, HIGH)

    if device == "fan":
        if action == "off":
            fan_override = False
            digitalWrite(FAN, LOW)
        elif action == "on":
            fan_override = True
            digitalWrite(FAN, HIGH)


client.onDone(response_received)


def main():
    pinMode(MOTION, IN)
    pinMode(LIGHT, OUT)
    pinMode(FAN, OUT)
    pinMode(AC, OUT)

    seconds = 0

    while True:
        motion = digitalRead(MOTION)
        raw_temperature = analogRead(TEMP)
        temperature = temperature_c(raw_temperature)
        occupied = motion > 0

        light_on = occupied
        fan_on = occupied
        ac_on = occupied and (
            ac_override is True or (ac_override is None and temperature >= 26.0)
        )

        if light_override is not None:
            light_on = light_override
        if fan_override is not None:
            fan_on = fan_override
        if ac_override is not None:
            ac_on = ac_override

        digitalWrite(LIGHT, HIGH if light_on else LOW)
        digitalWrite(FAN, HIGH if fan_on else LOW)
        digitalWrite(AC, HIGH if ac_on else LOW)

        print("Classroom:", "OCCUPIED" if occupied else "EMPTY")
        print("Temperature (C):", temperature)
        print("Motion:", motion)
        print("----------------------")

        if seconds % 5 == 0:
            payload = (
                '{"room_id":%d,"temperature":%.1f,"motion":%s,'
                '"light_on":%s,"fan_on":%s,"ac_on":%s}'
                % (
                    ROOM_ID,
                    temperature,
                    "true" if occupied else "false",
                    "true" if light_on else "false",
                    "true" if fan_on else "false",
                    "true" if ac_on else "false",
                )
            )
            print("Sending to backend:", payload)
            client.post(READING_URL, payload)

        if seconds % 2 == 0:
            print("Polling backend command:", COMMAND_URL)
            client.get(COMMAND_URL)

        seconds += 1
        sleep(1)


if __name__ == "__main__":
    main()
