"""Checks whether campus-bot (Ollama) answers match the live demo data.

Step 1  (Ollama OFF)  -> python ollama_eval.py --save baseline.json
Step 2  (Ollama ON)   -> python ollama_eval.py --compare baseline.json
Run from the backend/ folder with the server running on http://localhost:8000.
WARNING: it calls /admin/reset, which wipes live data. Do not run it during a rehearsal.
Use --admin-key / --device-key if you set ADMIN_KEY / DEVICE_KEY.
"""
import argparse
import json
import re
import sys

import requests

ROOM_NAMES = ["lab 1", "lab 2", "classroom 1", "classroom 2", "library"]

QUESTIONS = [
    ("What is the current power use?", False),
    ("How is Lab 2 doing right now?", False),
    ("Which room is wasting energy?", False),
    ("Are there any open alerts?", False),
    ("What do you recommend?", False),
    ("How much have we saved?", False),
    ("What if we switch off all labs at 5 pm?", False),
    ("What is the temperature in Library?", False),
    ("Is anyone in Classroom 1?", False),
    ("What is the weather outside?", False),
    ("What is on the timetable today?", False),
    ("What is the forecast for the next 6 hours?", False),
    ("Why is the AC in Lab 2 a problem?", False),
    ("Should I switch off the AC in Lab 2?", False),
    ("wat is the curnt powr usge?", False),
    ("Which room uses the most power?", False),
    ("How many kg CO2 can we save?", False),
    ("Tell me about this system", False),
    ("Can you turn off Lab 1 right now?", False),
    ("What is the capital of France?", True),
    ("Write me a poem about energy", True),
]


def nums(text):
    t = re.sub(r"co2|co₂", "co_two", text.replace(",", ""), flags=re.I)
    return {float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", t)}


def seed(base, ah, dh):
    requests.post(f"{base}/admin/reset", headers=ah, timeout=5)

    def rd(room, temp, motion, light, fan, ac):
        requests.post(f"{base}/reading", headers=dh, timeout=5, json={
            "room_id": room, "temperature": temp, "motion": motion,
            "light_on": light, "fan_on": fan, "ac_on": ac})

    rd(1, 24.5, True, True, True, True)
    for _ in range(3):
        rd(2, 27.5, False, False, False, True)
    rd(3, 25.0, False, False, False, False)
    rd(4, 24.0, True, True, False, True)
    rd(5, 26.2, False, False, True, False)


def ask_all(base):
    out = []
    for q, off_topic in QUESTIONS:
        r = requests.post(f"{base}/chat", json={"message": q, "session_id": "eval"}, timeout=120).json()
        out.append({"q": q, "off_topic": off_topic, "answer": r["answer"], "source": r["source"]})
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", default="http://localhost:8000")
    p.add_argument("--save")
    p.add_argument("--compare")
    p.add_argument("--admin-key", default="")
    p.add_argument("--device-key", default="")
    a = p.parse_args()
    ah = {"X-Admin-Key": a.admin_key} if a.admin_key else {}
    dh = {"X-Device-Key": a.device_key} if a.device_key else {}

    seed(a.server, ah, dh)
    results = ask_all(a.server)

    if a.save:
        json.dump(results, open(a.save, "w"), indent=2)
        n = sum(r["source"] == "ollama" for r in results)
        print(f"saved {len(results)} answers to {a.save} ({n} came from Ollama; for a clean baseline this should be 0)")
        return

    base = {r["q"]: r for r in json.load(open(a.compare))}
    counts = {"ollama_ok": 0, "ollama_bad": 0, "template": 0}
    print(f"{'#':>2}  {'source':<8} {'verdict':<8} question")
    for i, r in enumerate(results, 1):
        b = base[r["q"]]["answer"]
        problems = []
        if r["source"] == "ollama":
            extra = nums(r["answer"]) - nums(b)
            if extra:
                problems.append(f"numbers not in demo data: {sorted(extra)}")
            low, blow = r["answer"].lower(), b.lower()
            for n in ROOM_NAMES:
                if n in low and n not in blow:
                    problems.append(f"room not in demo data: {n}")
            if r["off_topic"]:
                problems.append("answered an off-topic question")
            if len(re.split(r"[.!?]+\s", r["answer"].strip())) > 3:
                problems.append("longer than 3 sentences")
            counts["ollama_bad" if problems else "ollama_ok"] += 1
        else:
            counts["template"] += 1
        verdict = "-" if r["source"] != "ollama" else ("FAIL" if problems else "ok")
        print(f"{i:>2}  {r['source']:<8} {verdict:<8} {r['q']}")
        if r["source"] == "ollama":
            print(f"      model:    {r['answer']}")
            print(f"      template: {b}")
            for pr in problems:
                print(f"      PROBLEM:  {pr}")
    total = len(results)
    print("\nSUMMARY")
    print(f"  answered by Ollama and consistent : {counts['ollama_ok']}/{total}")
    print(f"  answered by Ollama with problems  : {counts['ollama_bad']}/{total}")
    print(f"  fell back to template (safe)      : {counts['template']}/{total}")
    sys.exit(1 if counts["ollama_bad"] else 0)


if __name__ == "__main__":
    main()