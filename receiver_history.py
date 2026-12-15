"""Receiver history store for the v3 model (SQLite).

The v3 model reads the receiver's PAST activity (how many payments it received, how much, how recently).
This store keeps that history and answers one question per assessment: "what did this receiver receive
BEFORE now?" Only earlier records are counted, exactly as in training (cumulative counts over earlier rows).

Privacy
    * Receiver identifiers are stored as salted SHA-256 hashes, never in clear text.
    * Only the amount and the time are stored next to the hash. No sender, balance or name.
    * The default database is in memory. The Streamlit and Flask apps use a local file
      (data/receiver_history.sqlite), which is excluded from the release package.

Mapping to training features (Kaggle cell 7; one PaySim step = one hour)
    prev_count        number of earlier payments to this receiver
    prev_amount_sum   sum of their amounts (DZD)
    steps_since_last  whole hours since the latest earlier payment, -1 if none
    count_last_24h    earlier payments within the last 24 hours
"""
import hashlib
import os
import sqlite3
import threading
import time

DEFAULT_SALT = "qtrust-demo-salt"  # demonstration only; a deployment would load a secret salt


class ReceiverHistory:
    def __init__(self, path=":memory:", salt=None):
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._salt = (salt or os.environ.get("QTRUST_HISTORY_SALT") or DEFAULT_SALT).encode("utf-8")
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS receipts (rid TEXT NOT NULL, ts REAL NOT NULL, amount REAL NOT NULL)")
        self._db.execute("CREATE INDEX IF NOT EXISTS ix_receipts_rid_ts ON receipts (rid, ts)")
        self._db.commit()

    def _rid(self, receiver_id):
        return hashlib.sha256(self._salt + str(receiver_id).encode("utf-8")).hexdigest()

    def stats(self, receiver_id, now=None):
        """History of the receiver strictly before `now` (Unix seconds)."""
        if not receiver_id:
            return {"prev_count": 0, "prev_amount_sum": 0.0, "steps_since_last": -1, "count_last_24h": 0}
        now = time.time() if now is None else float(now)
        rid = self._rid(receiver_id)
        with self._lock:
            count, total, last = self._db.execute(
                "SELECT COUNT(*), COALESCE(SUM(amount), 0), MAX(ts) FROM receipts WHERE rid = ? AND ts <= ?",
                (rid, now)).fetchone()
            recent = self._db.execute(
                "SELECT COUNT(*) FROM receipts WHERE rid = ? AND ts <= ? AND ts >= ?",
                (rid, now, now - 24 * 3600)).fetchone()[0]
        return {
            "prev_count": int(count),
            "prev_amount_sum": float(total),
            "steps_since_last": int((now - last) // 3600) if last is not None else -1,
            "count_last_24h": int(recent),
        }

    def record(self, receiver_id, amount, now=None):
        if not receiver_id:
            return
        now = time.time() if now is None else float(now)
        with self._lock:
            self._db.execute("INSERT INTO receipts (rid, ts, amount) VALUES (?, ?, ?)",
                             (self._rid(receiver_id), now, float(amount)))
            self._db.commit()

    def size(self):
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0]

    def stored_identifiers(self):
        """For privacy tests: the identifiers as stored (hashes)."""
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT DISTINCT rid FROM receipts")]
