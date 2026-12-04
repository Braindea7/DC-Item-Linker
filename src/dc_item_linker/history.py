"""Price history of the auction house in SQLite, and the statistics shown in chat.

Every new snapshot stores the up to three cheapest price levels (unit price and units, as the in-game auction
house groups them) and the listed quantity of each item. Statistics use the reference price (median of those
three levels), so a single bait or scam listing is no spike.
Rows older than the retention window are deleted, so the file stays bounded (~100 MB for a busy house, 14 days).
"""

from __future__ import annotations

import sqlite3
import statistics
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from .auction import KEEP, Price

DAY = 86_400
SPARK = "▁▂▃▄▅▆▇█"
MIN_SNAPSHOTS = 12  # fewer data points give no verdict
CHEAP, EXPENSIVE = 0.85, 1.15  # current price relative to the median


class Verdict(Enum):
    GOOD = "good price"
    NORMAL = "normal price"
    HIGH = "above average"


@dataclass(frozen=True)
class Stats:
    days: int  # days of data, at most the retention window
    median: int  # median of the reference prices of all snapshots, copper
    low: int  # lowest reference price
    high: int  # highest reference price
    daily: tuple[int | None, ...]  # median reference price per day, oldest first, None = not listed that day
    verdict: Verdict | None  # None: too little data or not listed now
    change: float | None  # current reference price relative to the median, e.g. -0.18


def summarize(rows: list[tuple[int, int]], current: Price | None, now: float, days: int) -> Stats | None:
    """rows: (timestamp, reference price) per snapshot in which the item was listed."""
    if not rows:
        return None
    prices = [unit for _, unit in rows]
    median = round(statistics.median(prices))
    first_day = int((now - min(ts for ts, _ in rows)) // DAY)
    span = min(days, first_day + 1)
    by_day: list[list[int]] = [[] for _ in range(span)]
    for ts, unit in rows:
        index = span - 1 - int((now - ts) // DAY)
        if 0 <= index < span:
            by_day[index].append(unit)
    daily = tuple(round(statistics.median(day)) if day else None for day in by_day)
    verdict = change = None
    if current is not None and median > 0:
        ratio = current.reference / median
        change = ratio - 1
        if len(rows) >= MIN_SNAPSHOTS:
            verdict = Verdict.GOOD if ratio <= CHEAP else Verdict.HIGH if ratio >= EXPENSIVE else Verdict.NORMAL
    return Stats(span, median, min(prices), max(prices), daily, verdict, change)


def sparkline(values: tuple[int | None, ...]) -> str:
    known = [value for value in values if value is not None]
    if not known:
        return ""
    low, high = min(known), max(known)
    scale = (len(SPARK) - 1) / (high - low) if high > low else 0
    return "".join("·" if value is None else SPARK[round((value - low) * scale)] for value in values)


def _flat_levels(price: Price) -> tuple[int | None, ...]:
    """(p1, q1, p2, q2, p3, q3), NULL for missing levels."""
    levels = (*price.levels, *[(None, None)] * (KEEP - len(price.levels)))[:KEEP]
    return tuple(value for level in levels for value in level)


class PriceHistory:
    def __init__(self, path: str | Path, days: int):
        self._days = days
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.executescript(
            """
            PRAGMA journal_mode = WAL;
            CREATE TABLE IF NOT EXISTS snapshots (
                item_id  INTEGER NOT NULL,
                ts       INTEGER NOT NULL,  -- snapshot time, unix seconds
                p1       INTEGER NOT NULL,  -- cheapest price level: unit price, copper
                q1       INTEGER NOT NULL,  --   units at that price
                p2       INTEGER,           -- second cheapest price level, NULL if there is none
                q2       INTEGER,
                p3       INTEGER,           -- third cheapest price level
                q3       INTEGER,
                quantity INTEGER NOT NULL,  -- units listed in total
                PRIMARY KEY (item_id, ts)
            ) WITHOUT ROWID;
            CREATE INDEX IF NOT EXISTS snapshots_ts ON snapshots (ts);
            """
        )

    def record(self, ts: int, prices: dict[int, Price]) -> None:
        """Stores one snapshot; the same snapshot twice (e.g. after a restart) is stored once."""
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ((item_id, ts, *_flat_levels(price), price.quantity) for item_id, price in prices.items()),
            )
            self._db.execute("DELETE FROM snapshots WHERE ts < ?", (ts - self._days * DAY,))

    def stats(self, item_id: int, current: Price | None, now: float | None = None) -> Stats | None:
        now = time.time() if now is None else now
        rows = self._db.execute(
            "SELECT ts, p1, p2, p3 FROM snapshots WHERE item_id = ? AND ts >= ?",
            (item_id, int(now) - self._days * DAY),
        ).fetchall()
        references = [(ts, round(statistics.median(p for p in lowest if p is not None))) for ts, *lowest in rows]
        return summarize(references, current, now, self._days)

    def close(self) -> None:
        self._db.close()
