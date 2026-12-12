"""Historical replay: streams real I-BLEND 2017 energy & XGBoost forecast data."""
import csv
import os
import time

from config import REPLAY_STEPS_PER_SECOND, REPLAY_WINDOW

_DEFAULT_CSV = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ml",
    "outputs",
    "forecast_results.csv",
)
CSV_PATH = os.environ.get("SC_REPLAY_CSV", _DEFAULT_CSV)


def _load():
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:168]
    return [
        {
            "timestamp": r["timestamp"],
            "actual": round(float(r["actual_kwh"]), 2),
            "forecast": round(float(r.get("forecast_kwh") or r["xgb_pred"]), 2),
            "baseline": round(float(r.get("baseline_kwh") or r["pred_prev_week"]), 2),
        }
        for r in rows
    ]


DATA = _load()
_state = {"pos": 24.0, "playing": True, "speed": 1.0, "t": time.time()}


def _tick():
    now = time.time()
    if _state["playing"]:
        _state["pos"] += (now - _state["t"]) * REPLAY_STEPS_PER_SECOND * _state["speed"]
        if _state["pos"] >= len(DATA):
            _state["pos"] = 24.0
    _state["t"] = now


def control(action: str | None = None, speed: float | None = None):
    _tick()
    if action == "play":
        _state["playing"] = True
    elif action == "pause":
        _state["playing"] = False
    elif action == "reset":
        _state["pos"] = 24.0
    if speed is not None:
        _state["speed"] = max(0.5, min(float(speed), 20.0))
    return snapshot()


def window():
    _tick()
    i = int(_state["pos"])
    return DATA[max(0, i - REPLAY_WINDOW + 1): i + 1]


def snapshot():
    _tick()
    i = int(_state["pos"])
    return {
        "source": "replay",
        "step": i,
        "total": len(DATA),
        "playing": _state["playing"],
        "speed": _state["speed"],
        "point": DATA[i],
        "window": window(),
    }


def totals():
    """Baseline vs actual kWh over everything replayed so far."""
    _tick()
    seen = DATA[: int(_state["pos"]) + 1]
    return {
        "baseline_kwh": round(sum(p["baseline"] for p in seen), 1),
        "actual_kwh": round(sum(p["actual"] for p in seen), 1),
    }
