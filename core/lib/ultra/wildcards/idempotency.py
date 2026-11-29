"""SQLite-backed idempotency ledger: retry jobs without duplicating work."""

import contextlib
import sqlite3
import time
import uuid

RUNNING, COMPLETED, FAILED = "running", "completed", "failed"


class AlreadyDone(Exception):
    """The key already completed; `.result` holds the prior outcome."""

    def __init__(self, key: str, result):
        super().__init__(f"already completed: {key}")
        self.key = key
        if isinstance(result, dict) and "result" in result:
            self.result = result["result"]
        else:
            self.result = result


class InFlight(Exception):
    """Another live holder currently owns this key."""


class IdempotencyLedger:
    def __init__(self, db_path: str, clock=time.time):
        self.clock = clock
        self.db = sqlite3.connect(db_path, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.execute("""CREATE TABLE IF NOT EXISTS idem (
            key TEXT PRIMARY KEY,
            state TEXT NOT NULL,
            result BLOB,
            holder TEXT,
            token INTEGER NOT NULL DEFAULT 0,
            touched_at REAL NOT NULL)""")

    @contextlib.contextmanager
    def _tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def begin(self, key: str, ttl: float = 300.0) -> int:
        """Claim a key. Returns the fencing token for complete()/fail().
        Raises AlreadyDone if completed, InFlight if a live holder exists.
        A stale 'running' claim (touched_at older than ttl) is taken over."""
        holder = uuid.uuid4().hex
        now = self.clock()
        with self._tx() as db:
            row = db.execute(
                "SELECT state, holder, token, touched_at, result FROM idem WHERE key=?",
                (key,),
            ).fetchone()
            if row:
                state, _, token, touched, result = row
                if state == COMPLETED:
                    raise AlreadyDone(key, result)
                if state == RUNNING and (now - touched) <= ttl:
                    raise InFlight(f"key {key} held elsewhere")
                new_token = token + 1
                db.execute(
                    "UPDATE idem SET state=?, holder=?, token=?, touched_at=? WHERE key=?",
                    (RUNNING, holder, new_token, now, key),
                )
                return new_token
            db.execute(
                "INSERT INTO idem (key, state, holder, token, touched_at) VALUES (?, ?, ?, 1, ?)",
                (key, RUNNING, holder, now),
            )
            return 1

    def complete(self, key: str, token: int, result: bytes) -> None:
        """Record success. Rejects stale tokens (crashed rival woke up late)."""
        with self._tx() as db:
            row = db.execute("SELECT state, token FROM idem WHERE key=?", (key,)).fetchone()
            if not row or row[0] != RUNNING or row[1] != token:
                raise InFlight(f"fence rejected for {key}: not the current holder")
            db.execute(
                "UPDATE idem SET state=?, result=?, touched_at=? WHERE key=?",
                (COMPLETED, result, self.clock(), key),
            )

    def fail(self, key: str, token: int) -> None:
        with self._tx() as db:
            row = db.execute("SELECT state, token FROM idem WHERE key=?", (key,)).fetchone()
            if not row or row[0] != RUNNING or row[1] != token:
                raise InFlight(f"fence rejected for {key}: not the current holder")
            db.execute(
                "UPDATE idem SET state=?, touched_at=? WHERE key=?",
                (FAILED, self.clock(), key),
            )

    def get(self, key: str):
        row = self.db.execute("SELECT state, result FROM idem WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        return {"state": row[0], "result": row[1]}

    def close(self) -> None:
        self.db.close()
