"""
Fake Packet Tracer board. Posts readings like Person 1's board would AND polls
/command/next, so the whole Approve -> device off -> savings loop works without
Packet Tracer.

    python fake_sensor.py                  # 5 rooms, story in Lab 2 (room 2), repeats
    python fake_sensor.py --no-repeat      # story only once
    python fake_sensor.py --server http://localhost:8000 --interval 2 --key my-device-key
"""
import argparse
import os
import random
import time

import requests

p = argparse.ArgumentParser()
p.add_argument("--server", default="http://localhost:8000")
p.add_argument("--interval", type=float, default=2.0)
p.add_argument("--no-repeat", action="store_true")
p.add_argument("--key", default=os.environ.get("DEVICE_KEY", ""), help="Device key (X-Device-Key)")
args = p.parse_args()

HEADERS = {"X-Device-Key": args.key} if args.key else {}
ROOM_IDS = [1, 2, 3, 4, 5]
STORY_ROOM = 2
state = {
    r: {"temp": 26.0 + r * 0.3, "motion": True, "light_on": True, "fan_on": True, "ac_on": r != 2}
    for r in ROOM_IDS
}
state[STORY_ROOM].update(ac_on=True, light_on=False, fan_on=False)  # clean story: only the AC is wasted
tick = 0
off_since = None
story_done = False

print(f"fake sensor -> {args.server}  (Ctrl+C to stop)")
while True:
    tick += 1
    s2 = state[STORY_ROOM]

    # --- the story in room 2: people leave at tick 4, AC stays on
    if tick == 4 and not story_done:
        s2["motion"] = False
    # after the AC is switched off, wait a bit, then people come back (repeat the story)
    if not s2["ac_on"] and off_since is None:
        off_since = tick
        story_done = True
    if off_since and not args.no_repeat and tick - off_since == 8:
        s2.update(motion=True, ac_on=True)
    if off_since and not args.no_repeat and tick - off_since == 12:
        s2["motion"] = False
        off_since = None
        story_done = False

    for rid in ROOM_IDS:
        s = state[rid]
        if rid != STORY_ROOM:
            s["motion"] = random.random() > 0.15       # other rooms stay occupied
        s["temp"] += random.uniform(-0.2, 0.2) + (0.1 if s["ac_on"] is False else -0.05)
        s["temp"] = max(22.0, min(33.0, s["temp"]))
        try:
            res = requests.post(
                f"{args.server}/reading",
                headers=HEADERS,
                json={
                    "room_id": rid, "temperature": round(s["temp"], 1), "motion": s["motion"],
                    "light_on": s["light_on"], "fan_on": s["fan_on"], "ac_on": s["ac_on"],
                },
                timeout=3,
            )
            if res.status_code == 401:
                print("auth failed on /reading (pass --key or set DEVICE_KEY)")
                break
            res.raise_for_status()
        except requests.RequestException as e:
            print("server not reachable:", e.__class__.__name__)
            break

        # act like the board: ask for waiting commands and obey them
        try:
            poll = requests.get(f"{args.server}/command/next", params={"room": rid}, headers=HEADERS, timeout=3)
            if poll.status_code == 401:
                print("auth failed on /command/next (pass --key or set DEVICE_KEY)")
                break
            poll.raise_for_status()
            cmd = poll.json().get("command")
        except requests.RequestException:
            cmd = None
        if cmd:
            state[cmd["room_id"]][f"{cmd['device']}_on"] = cmd["action"] == "on"
            print(f"  command received: room {cmd['room_id']} {cmd['device']} -> {cmd['action']}")

    time.sleep(args.interval)
