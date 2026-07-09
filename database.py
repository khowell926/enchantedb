"""SQLite persistence for picks and the running win/loss record.

This is the "DB" in *enchantedb*: every pick and parlay posted by the bot is
stored here so the record (W-L and net units) can be computed on demand.
"""

import os
import sqlite3
from datetime import datetime, timezone

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS picks (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id      INTEGER NOT NULL,
    message_id    INTEGER,
    channel_id    INTEGER,
    author_id     INTEGER NOT NULL,
    kind          TEXT NOT NULL,          -- 'single' or 'parlay'
    title         TEXT NOT NULL,
    details       TEXT NOT NULL,          -- human-readable body / legs
    odds          TEXT,                   -- e.g. '+250'
    units         REAL NOT NULL DEFAULT 1,
    boost         INTEGER NOT NULL DEFAULT 0,  -- profit boost %, 0 if none
    tier          TEXT NOT NULL DEFAULT 'free', -- 'free' or 'vip'
    result        TEXT NOT NULL DEFAULT 'pending', -- pending|won|lost|push
    created_at    TEXT NOT NULL,
    graded_at     TEXT
);

CREATE TABLE IF NOT EXISTS crypto_alerts (
    guild_id    INTEGER PRIMARY KEY,
    channel_id  INTEGER NOT NULL,
    enabled     INTEGER NOT NULL DEFAULT 1,
    updated_at  TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(config.DATABASE_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def add_pick(**fields) -> int:
    """Insert a pick and return its row id."""
    fields.setdefault("created_at", _now())
    cols = ", ".join(fields.keys())
    placeholders = ", ".join("?" for _ in fields)
    with connect() as conn:
        cur = conn.execute(
            f"INSERT INTO picks ({cols}) VALUES ({placeholders})",
            tuple(fields.values()),
        )
        return cur.lastrowid


def set_message(pick_id: int, message_id: int, channel_id: int) -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE picks SET message_id = ?, channel_id = ? WHERE id = ?",
            (message_id, channel_id, pick_id),
        )


def get_pick(pick_id: int):
    with connect() as conn:
        return conn.execute("SELECT * FROM picks WHERE id = ?", (pick_id,)).fetchone()


def grade_pick(pick_id: int, result: str) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "UPDATE picks SET result = ?, graded_at = ? WHERE id = ?",
            (result, _now(), pick_id),
        )
        return cur.rowcount > 0


def record(guild_id: int) -> dict:
    """Return aggregate W/L stats and net units for a guild."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT result, units, odds, boost FROM picks "
            "WHERE guild_id = ? AND result != 'pending'",
            (guild_id,),
        ).fetchall()

    wins = losses = pushes = 0
    net_units = 0.0
    for r in rows:
        if r["result"] == "won":
            wins += 1
            net_units += _profit_units(r["units"], r["odds"], r["boost"])
        elif r["result"] == "lost":
            losses += 1
            net_units -= r["units"]
        elif r["result"] == "push":
            pushes += 1

    graded = wins + losses
    win_rate = (wins / graded * 100) if graded else 0.0
    return {
        "wins": wins,
        "losses": losses,
        "pushes": pushes,
        "win_rate": win_rate,
        "net_units": net_units,
    }


def _profit_units(units: float, odds, boost: int) -> float:
    """Convert American odds + stake (in units) into profit in units."""
    multiplier = _american_to_multiplier(odds)
    profit = units * multiplier
    if boost:
        profit *= 1 + boost / 100.0
    return profit


def _american_to_multiplier(odds) -> float:
    """Profit multiplier per unit staked. Defaults to even money (1.0)."""
    try:
        value = int(str(odds).replace("+", "").strip()) if odds else 100
    except (TypeError, ValueError):
        return 1.0
    if str(odds).strip().startswith("-"):
        return 100.0 / abs(value)
    return abs(value) / 100.0


# --- Crypto alert subscriptions -------------------------------------------

def set_crypto_alerts(guild_id: int, channel_id: int, enabled: bool) -> None:
    """Enable/disable scheduled crypto alerts for a guild + target channel."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO crypto_alerts (guild_id, channel_id, enabled, updated_at) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET "
            "channel_id = excluded.channel_id, "
            "enabled = excluded.enabled, "
            "updated_at = excluded.updated_at",
            (guild_id, channel_id, 1 if enabled else 0, _now()),
        )


def get_crypto_alerts(guild_id: int):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM crypto_alerts WHERE guild_id = ?", (guild_id,)
        ).fetchone()


def active_crypto_alerts() -> list:
    """All guilds with alerts currently enabled (for the scheduled loop)."""
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM crypto_alerts WHERE enabled = 1"
        ).fetchall()
