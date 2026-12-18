"""Bounded durable operational measurements; no URLs, identities or document bodies."""

import math
import sqlite3
import threading
import time
from contextlib import closing


class Metrics:
    def __init__(self, root, batch=200, interval=10):
        self.path = root / "telemetry.sqlite3"
        self.lock = threading.Lock()
        self.pending = []
        self.batch = batch
        self.interval = interval
        self.flushed = time.monotonic()
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(
                "PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY,at INTEGER NOT NULL,route TEXT NOT NULL,ms REAL NOT NULL,status INTEGER NOT NULL); CREATE INDEX IF NOT EXISTS requests_at ON requests(at);"
            )

    def record(self, route, ms, status):
        """Buffer one sample in memory; True when the caller should flush the batch."""
        # Route templates only. Unknown routes never contain arbitrary path content.
        with self.lock:
            self.pending.append((int(time.time()), route, round(ms, 2), status))
            return len(self.pending) >= self.batch or time.monotonic() - self.flushed >= self.interval

    def flush(self):
        with self.lock:
            rows, self.pending = self.pending, []
            self.flushed = time.monotonic()
            if not rows:
                return
            try:
                with closing(sqlite3.connect(self.path, timeout=2)) as db:
                    db.executemany("INSERT INTO requests(at,route,ms,status) VALUES(?,?,?,?)", rows)
                    db.execute(
                        "DELETE FROM requests WHERE at<? OR id <= (SELECT coalesce(max(id),0)-50000 FROM requests)",
                        (int(time.time()) - 30 * 86400,),
                    )
                    db.commit()
            except sqlite3.Error:
                # Keep the samples for the next flush, bounded like the table itself.
                self.pending = (rows + self.pending)[-50000:]
                raise

    def route(self, route):
        """Typical and p95 time of one route, reading only that route's samples."""
        try:
            self.flush()
        except sqlite3.Error:
            pass
        with self.lock, closing(sqlite3.connect(self.path)) as db:
            times = [r[0] for r in db.execute("SELECT ms FROM requests WHERE route=? ORDER BY ms", (route,))]
        if not times:
            return None
        return dict(route=route, samples=len(times), p50_ms=times[max(0, math.ceil(len(times) * 0.5) - 1)],
                    p95_ms=times[max(0, math.ceil(len(times) * 0.95) - 1)])

    def report(self):
        try:
            self.flush()
        except sqlite3.Error:
            pass
        with self.lock, closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                "SELECT at,route,ms,status FROM requests ORDER BY id"
            ).fetchall()
        groups = {}
        for at, route, ms, status in rows:
            g = groups.setdefault(route, {"times": [], "errors": 0})
            g["times"].append(ms)
            g["errors"] += status >= 500

        def percentile(values, p):
            return values[max(0, math.ceil(len(values) * p) - 1)]

        return {
            "window": "Last 30 days, up to 50000 requests; persists across restarts",
            "since": rows[0][0] if rows else None,
            "until": rows[-1][0] if rows else None,
            "samples": len(rows),
            "routes": [
                dict(
                    route=k,
                    samples=len(g["times"]),
                    p50_ms=percentile(sorted(g["times"]), 0.5),
                    p95_ms=percentile(sorted(g["times"]), 0.95),
                    server_errors=g["errors"],
                )
                for k, g in groups.items()
            ],
        }
