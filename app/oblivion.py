"""OBLIVION-lite: GDPR Art.17 / CCPA 1798.105 deletion-request tracker.

Local-first, stdlib-only. Episodes are tracked in SQLite; every state
transition is hash-chained (tamper-evident); checkpoint updates are
version-fenced (v_in > v_t) CAS-style. Designed so auditchain, casstore,
idempotency and filelock wildcards can replace the inline implementations
once signatures are confirmed (see INTEGRATION SEAMS).
"""
from __future__ import annotations
import hashlib, hmac, json, os, re, sqlite3, threading, uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GENESIS = "0" * 64
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
VALID_OUTCOMES = {"opened", "emailed", "awaiting_response",
                  "confirmed_deleted", "declined", "stalled", "escalated"}
MAX_BODY_BYTES = 64 * 1024

def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def _digest(prev: str, record: dict) -> str:
    payload = json.dumps(record, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev + payload).encode()).hexdigest()

class VersionConflict(RuntimeError): pass
class ValidationError(ValueError): pass

class OblivionEngine:
    """All persistence logic; the HTTP layer is a thin shell over this."""

    def __init__(self, db_path: str):
        self.db = sqlite3.connect(db_path, isolation_level=None, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS episodes (
            id TEXT PRIMARY KEY, service TEXT NOT NULL, jurisdiction TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'opened', version INTEGER NOT NULL DEFAULT 1,
            opened_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, episode_id TEXT NOT NULL,
            ts TEXT NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL,
            prev_hash TEXT NOT NULL, hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS aliases (
            alias TEXT PRIMARY KEY, canonical TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS idempotency (
            req_key TEXT PRIMARY KEY, result TEXT NOT NULL, created_at TEXT NOT NULL);
        """)

    # ---- helpers ----
    def resolve_service(self, name: str) -> str:
        row = self.db.execute("SELECT canonical FROM aliases WHERE alias=?",
                              (name.lower(),)).fetchone()
        return row[0] if row else name.lower()

    def _require_slug(self, s: str, field: str) -> str:
        if not SLUG_RE.match(s):
            raise ValidationError(f"{field} must match {SLUG_RE.pattern}")
        return s

    # ---- episodes ----
    def start_episode(self, service: str, jurisdiction: str, req_key: str | None = None) -> dict:
        if req_key:  # INTEGRATION SEAM: delegable to wildcards.idempotency.IdempotencyLedger
            prior = self.db.execute("SELECT result FROM idempotency WHERE req_key=?",
                                    (req_key,)).fetchone()
            if prior: return json.loads(prior[0])
        self._require_slug(jurisdiction, "jurisdiction")
        canonical = self.resolve_service(self._require_slug(service, "service"))
        eid = uuid.uuid4().hex
        now = utcnow()
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("INSERT INTO episodes VALUES(?,?,?,?,1,?,?)",
                            (eid, canonical, jurisdiction, "opened", now, now))
            self._append_event(eid, "episode_opened", {"service": canonical})
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise
        result = {"episode_id": eid, "service": canonical, "status": "opened", "version": 1}
        if req_key:
            self.db.execute("INSERT INTO idempotency VALUES(?,?,?)",
                            (req_key, json.dumps(result), now))
        return result

    def record_outcome(self, episode_id: str, status: str, expect_version: int,
                       req_key: str | None = None) -> dict:
        if status not in VALID_OUTCOMES:
            raise ValidationError(f"status must be one of {sorted(VALID_OUTCOMES)}")
        if req_key:
            prior = self.db.execute("SELECT result FROM idempotency WHERE req_key=?",
                                    (req_key,)).fetchone()
            if prior: return json.loads(prior[0])
        self.db.execute("BEGIN IMMEDIATE")
        try:  # INTEGRATION SEAM: this CAS loop is casstore semantics in SQL
            row = self.db.execute(
                "SELECT version FROM episodes WHERE id=?", (episode_id,)).fetchone()
            if row is None:
                self.db.execute("ROLLBACK")
                raise ValidationError("episode_not_found")
            if row[0] != expect_version:
                self.db.execute("ROLLBACK")
                raise VersionConflict(f"expected v{expect_version}, found v{row[0]}")
            now = utcnow()
            self.db.execute(
                "UPDATE episodes SET status=?, version=?, updated_at=? WHERE id=?",
                (status, expect_version + 1, now, episode_id))
            self._append_event(episode_id, "outcome_recorded",
                               {"status": status, "version": expect_version + 1})
            self.db.execute("COMMIT")
        except BaseException:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
            raise
        result = {"episode_id": episode_id, "status": status,
                  "version": expect_version + 1}
        if req_key:
            self.db.execute("INSERT INTO idempotency VALUES(?,?,?)",
                            (req_key, json.dumps(result), utcnow()))
        return result

    def list_episodes(self) -> list:
        return [dict(zip(("id", "service", "jurisdiction", "status", "version",
                          "opened_at", "updated_at"), r))
                for r in self.db.execute("SELECT * FROM episodes ORDER BY updated_at DESC")]

    # ---- tamper-evident chain ----
    # INTEGRATION SEAM: delegable to wildcards.auditchain.AuditChain
    def _append_event(self, episode_id: str, kind: str, data: dict) -> None:
        row = self.db.execute(
            "SELECT hash FROM events WHERE episode_id=? ORDER BY seq DESC LIMIT 1",
            (episode_id,)).fetchone()
        prev = row[0] if row else GENESIS
        rec = {"episode_id": episode_id, "kind": kind, "data": data, "ts": utcnow()}
        self.db.execute("INSERT INTO events(episode_id, ts, kind, data, prev_hash, hash)"
                        " VALUES(?,?,?,?,?,?)",
                        (episode_id, rec["ts"], kind,
                         json.dumps(data, separators=(",", ":")), prev,
                         _digest(prev, rec)))

    def verify_chain(self, episode_id: str) -> bool:
        prev = GENESIS
        for ts, kind, data, p_hash, c_hash in self.db.execute(
                "SELECT ts, kind, data, prev_hash, hash FROM events"
                " WHERE episode_id=? ORDER BY seq", (episode_id,)):
            rec = {"episode_id": episode_id, "kind": kind,
                   "data": json.loads(data), "ts": ts}
            if p_hash != prev or _digest(prev, rec) != c_hash:
                return False
            prev = c_hash
        return True

    def add_alias(self, alias: str, canonical: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO aliases VALUES(?,?)",
                        (self._require_slug(alias, "alias"),
                         self._require_slug(canonical, "canonical")))

# ---- email rendering (no network; you send from your own account) ----
GDPR_BODY = """To the Data Protection Officer of {service},

Under Article 17 of Regulation (EU) 2016/679 (GDPR), I request the erasure
of all personal data you hold about me, including data shared with third
parties. Reference: {user_ref}.

Per Article 12(3), please confirm completion within one month of receipt,
or state your grounds for refusal. Failing that, I will lodge a complaint
with my competent supervisory authority under Article 77.

Regards,
[Your name — supplied by sender, deliberately not stored here]"""

CCPA_BODY = """To the Privacy Officer of {service},

Under California Civil Code 1798.105 (CCPA), I request deletion of all
personal information you maintain about me. Reference: {user_ref}.

Please confirm receipt within 45 days as required, and complete deletion
subject to the statutory exceptions. I reserve my right against unlawful
discrimination per 1798.125.

Regards,
[Your name — supplied by sender, deliberately not stored here]"""

def render_email(service: str, jurisdiction: str, user_ref: str) -> dict:
    if jurisdiction not in ("gdpr", "ccpa"):
        raise ValidationError("jurisdiction must be 'gdpr' or 'ccpa'")
    body = GDPR_BODY.format(service=service, user_ref=user_ref) \
        if jurisdiction == "gdpr" else CCPA_BODY.format(service=service, user_ref=user_ref)
    subj = {"gdpr": "Erasure Request — GDPR Article 17",
            "ccpa": "Deletion Request — CCPA 1798.105"}[jurisdiction]
    return {"subject": subj.format(service=service), "body": body}

# ---- loopback API (auth via X-Oblivion-Token, constant-time compare) ----
def make_handler(engine: OblivionEngine, token: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _send(self, code: int, obj: dict) -> None:
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def _authed(self) -> bool:
            return hmac.compare_digest(
                self.headers.get("X-Oblivion-Token", "").encode(), token.encode())
        def do_GET(self):
            if not self._authed(): return self._send(401, {"error": "unauthorized"})
            if self.path == "/health":
                return self._send(200, {"ok": True, "service": "oblivion-lite"})
            if self.path == "/episodes":
                return self._send(200, {"episodes": engine.list_episodes()})
            self._send(404, {"error": "not_found"})
        def do_POST(self):
            if not self._authed(): return self._send(401, {"error": "unauthorized"})
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_BODY_BYTES: return self._send(413, {"error": "payload_too_large"})
            try:
                req = json.loads(self.rfile.read(length) or b"{}")
                routes = {
                    "/episodes/start": lambda: engine.start_episode(
                        req["service"], req.get("jurisdiction", "gdpr"),
                        req_key=req.get("req_key")),
                    "/episodes/outcome": lambda: engine.record_outcome(
                        req["episode_id"], req["status"],
                        expect_version=int(req["expect_version"]),
                        req_key=req.get("req_key")),
                    "/emails/enhance": lambda: render_email(
                        req["service"], req.get("jurisdiction", "gdpr"),
                        req.get("user_ref", "acct:" + req["service"][:8])),
                    "/aliases": lambda: engine.add_alias(req["alias"], req["canonical"]),
                }
                return self._send(200, routes[self.path]())
            except KeyError as e:
                return self._send(400, {"error": f"missing_field_{e}"})
            except (ValidationError, json.JSONDecodeError) as e:
                return self._send(400, {"error": str(e)})
            except VersionConflict as e:
                return self._send(409, {"error": "version_conflict", "detail": str(e)})
    return Handler

def serve(db_path: str, port: int = 8765) -> ThreadingHTTPServer:
    from wildcards.tokenvault import load_or_create, verify  # INTEGRATION SEAM
    token = load_or_create(env_var="OBLIVION_TOKEN")
    engine = OblivionEngine(db_path)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine, token))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv

if __name__ == "__main__":
    srv = serve(os.environ.get("OBLIVION_DB", "oblivion.db"))
    print(f"OBLIVION-lite on http://127.0.0.1:{srv.server_port} (ctrl-c to stop)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.shutdown()
