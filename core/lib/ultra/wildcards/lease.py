"""Single-worker leases with expiry and monotonic fencing tokens.

acquire() bumps a global counter under BEGIN IMMEDIATE, so every new owner
gets a strictly higher token than every previous owner — stale holders
carrying old tokens can be rejected by any shared resource they touch
(the epoch/fencing discipline from the Durable Objects design, localized).
"""
import sqlite3
import time


class LeaseBusy(Exception):
    """The lease is held by another live owner."""


class LostLease(Exception):
    """Renew/release attempted by a non-owner or with a stale token."""


class Lease:
    __slots__ = ("name", "owner", "token", "expires_at")

    def __init__(self, name, owner, token, expires_at):
        self.name, self.owner, self.token = name, owner, token
        self.expires_at = expires_at


class LeaseManager:
    def __init__(self, db_path: str, clock=time.time):
        self.clock = clock
        self.db = sqlite3.connect(db_path, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA busy_timeout=5000")
        self.db.execute("""CREATE TABLE IF NOT EXISTS leases (
            name TEXT PRIMARY KEY,
            owner TEXT NOT NULL,
            token INTEGER NOT NULL,
            expires_at REAL NOT NULL)""")

    def _tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield self.db
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def acquire(self, name: str, owner: str, ttl: float = 60.0) -> Lease:
        """Grant the lease if free or expired. New token > every prior token."""
        now = self.clock()
        expires = now + ttl
        with self._tx() as db:
            row = db.execute("SELECT owner, token, expires_at FROM leases "
                             "WHERE name=?", (name,)).fetchone()
            if row and row[2] > now:
                raise LeaseBusy(f"lease {name} held by {row[0]} until {row[2]}")
            token = (row[1] if row else 0) + 1
            db.execute("INSERT INTO leases (name, owner, token, expires_at) "
                       "VALUES (?, ?, ?, ?) ON CONFLICT(name) DO UPDATE SET "
                       "owner=excluded.owner, token=excluded.token, "
                       "expires_at=excluded.expires_at",
                       (name, owner, token, expires))
        return Lease(name, owner, token, expires)

    def renew(self, lease: Lease, ttl: float = 60.0) -> Lease:
        now = self.clock()
        with self._tx() as db:
            row = db.execute("SELECT owner, token, expires_at FROM leases "
                             "WHERE name=?", (lease.name,)).fetchone()
            if not row or row[0] != lease.owner or row[1] != lease.token:
                raise LostLease(f"lease {lease.name} lost by {lease.owner}")
            if row[2] <= now:
                raise LostLease(f"lease {lease.name} expired before renew")
            lease.expires_at = now + ttl
            db.execute("UPDATE leases SET expires_at=? WHERE name=?",
                       (lease.expires_at, lease.name))
        return lease

    def release(self, lease: Lease) -> None:
        with self._tx() as db:
            row = db.execute("SELECT owner, token FROM leases "
                             "WHERE name=?", (lease.name,)).fetchone()
            if row and row[0] == lease.owner and row[1] == lease.token:
                db.execute("DELETE FROM leases WHERE name=?", (lease.name,))
            else:
                raise LostLease(f"lease {lease.name} not owned by {lease.owner}")
