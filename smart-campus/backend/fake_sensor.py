"""
Fake Packet Tracer board. Posts readings like Person 1's board would AND polls
/command/next, so the whole Approve -> device off -> savings loop works without
Packet Tracer.

    python fake_sensor.py                  # 5 rooms, story in Lab 2 (room 2), repeats
    python fake_sensor.py --no-repeat      # story only once
    python fake_sensor.py --server http://localhost:8000 --interval 2
"""
import argparse
import random
import time

import requests

p = argparse.ArgumentParser()
p.add_argument("--server", default="http://localhost:8000")
p.add_argument("--interval", type=float, default=2.0)
p.add_argument("--no-repeat", action="store_true")
args = p.parse_args()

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
            requests.post(f"{args.server}/reading", json={
                "room_id": rid, "temperature": round(s["temp"], 1), "motion": s["motion"],
                "light_on": s["light_on"], "fan_on": s["fan_on"], "ac_on": s["ac_on"],
            }, timeout=3)
        except requests.RequestException as e:
            print("server not reachable:", e.__class__.__name__)
            break

        # act like the board: ask for waiting commands and obey them
        try:
            cmd = requests.get(f"{args.server}/command/next", params={"room": rid}, timeout=3).json().get("command")
        except requests.RequestException:
            cmd = None
        if cmd:
            state[cmd["room_id"]][f"{cmd['device']}_on"] = cmd["action"] == "on"
            print(f"  command received: room {cmd['room_id']} {cmd['device']} -> {cmd['action']}")

    time.sleep(args.interval)
