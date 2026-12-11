"""Shared loader for backend/config.py and backend/data/ CSV files."""
import csv
import pathlib
import sys

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = BACKEND_DIR / "data"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import config  # noqa: E402


def load_csv(filename: str) -> list[dict]:
    """Read a CSV file from backend/data/ as a list of row dicts."""
    with open(DATA_DIR / filename, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
