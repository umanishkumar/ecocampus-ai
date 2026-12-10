"""SQLite helpers. One small connection per call - plenty for a demo."""
import os
import sqlite3
from datetime import datetime, timezone

DB_PATH = os.environ.get(
    "SC_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "smartcampus.db")
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id INTEGER, timestamp TEXT, temperature REAL,
  motion INTEGER, light_on INTEGER, fan_on INTEGER, ac_on INTEGER,
  received_at TEXT
);
CREATE TABLE IF NOT EXISTS commands (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id INTEGER, device TEXT, action TEXT,
  status TEXT,            -- queued | sent | failed | dry_run | refused
  approved_by TEXT, recommendation_id INTEGER, detail TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  room_id INTEGER, device TEXT, type TEXT, message TEXT,
  status TEXT,            -- open | resolved
  created_at TEXT, resolved_at TEXT
);
CREATE TABLE IF NOT EXISTS recommendations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  alert_id INTEGER, room_id INTEGER, device TEXT, action TEXT,
  kwh REAL, rupees REAL, co2 REAL, reason TEXT,
  status TEXT,            -- pending | approved | rejected | expired
  created_at TEXT, decided_at TEXT, decided_by TEXT
);
CREATE TABLE IF NOT EXISTS savings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  recommendation_id INTEGER, room_id INTEGER, device TEXT,
  kwh REAL, rupees REAL, co2 REAL,
  status TEXT,            -- pending | confirmed
  created_at TEXT, confirmed_at TEXT
);
"""

TABLES = ["readings", "commands", "alerts", "recommendations", "savings"]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _conn() as c:
        c.executescript(SCHEMA)


def q(sql, params=()):
    """Select -> list of dicts."""
    with _conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def one(sql, params=()):
    rows = q(sql, params)
    return rows[0] if rows else None


def ex(sql, params=()):
    """Insert/update -> last row id."""
    with _conn() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def reset():
    with _conn() as c:
        for t in TABLES:
            c.execute(f"DELETE FROM {t}")
