"""Makes data/replay_sample.csv (7 days, hourly) so replay works before Person 3
hands over the real Kaggle data.  Replace the CSV with the real one, keeping the
columns:  timestamp, actual_kwh, forecast_kwh, baseline_kwh
Run:  python gen_replay.py
"""
import csv
import math
import os
import random
from datetime import datetime, timedelta

random.seed(7)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "replay_sample.csv")
os.makedirs(os.path.dirname(out), exist_ok=True)
t = datetime(2026, 3, 2, 0, 0)
with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["timestamp", "actual_kwh", "forecast_kwh", "baseline_kwh"])
    for i in range(24 * 7):
        h = t.hour
        weekend = t.weekday() >= 5
        shape = 0.25 if (h < 7 or h > 21) else 1.0
        shape *= 0.5 if weekend else 1.0
        forecast = 30 + 45 * shape + 5 * math.sin(i / 5)
        baseline = forecast * 1.12
        actual = forecast + random.uniform(-6, 6) + (8 if h in (19, 20, 21) else 0)  # evening waste
        w.writerow([t.isoformat(), round(actual, 2), round(forecast, 2), round(baseline, 2)])
        t += timedelta(hours=1)
print("wrote", out)
