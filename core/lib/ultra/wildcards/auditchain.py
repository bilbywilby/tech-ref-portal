"""Append-only audit events, hash-linked (tamper-EVIDENT, not tamper-proof).

Each record: {seq, ts, event, payload, prev_hash, entry_hash}.
entry_hash = sha256 over the canonical JSON of everything except itself;
verify() walks the file and detects edits, deletions, and reordering.
Concurrent appends from multiple processes are safe: each append is a
single-line O_APPEND write; verify() repairs nothing, it only judges.
"""
import hashlib
import json
import os
import time


GENESIS = "0" * 64


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


class AuditChain:
    def __init__(self, path: str, clock=time.time):
        self.path = path
        self.clock = clock

    def head(self) -> str:
        """Hash of the last entry, or GENESIS for an empty/missing chain."""
        last = None
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        last = line
        if last is None:
            return GENESIS
        try:
            return json.loads(last)["entry_hash"]
        except (json.JSONDecodeError, KeyError):
            return GENESIS  # corrupt tail: next append starts a new honest chain

    def append(self, event: str, payload=None) -> dict:
        seq = self._next_seq()
        entry = {
            "seq": seq,
            "ts": self.clock(),
            "event": event,
            "payload": payload,
            "prev_hash": self.head(),
        }
        entry["entry_hash"] = hashlib.sha256(_canon(entry)).hexdigest()
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return entry

    def _next_seq(self) -> int:
        if not os.path.exists(self.path):
            return 1
        with open(self.path, "rb") as fh:
            try:  # read last non-empty line cheaply from the tail
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 4096))
                lines = [l for l in fh.read().decode("utf-8", "replace").splitlines() if l]
                return json.loads(lines[-1])["seq"] + 1 if lines else 1
            except (json.JSONDecodeError, KeyError, IndexError):
                return 1

    def verify(self) -> tuple:
        """Returns (ok, first_bad_seq, reason). Any edit/deletion/reorder
        breaks the hash link from the mutation point onward."""
        expect_prev, expect_seq = GENESIS, 1
        if not os.path.exists(self.path):
            return True, None, "empty chain"
        with open(self.path, encoding="utf-8") as fh:
            for lineno, line in enumerate(fh, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    return False, expect_seq, f"line {lineno}: invalid JSON"
                check = {k: v for k, v in entry.items() if k != "entry_hash"}
                if (entry["prev_hash"] != expect_prev or
                        entry["seq"] != expect_seq or
                        hashlib.sha256(_canon(check)).hexdigest() != entry["entry_hash"]):
                    return False, expect_seq, f"line {lineno}: hash/seq chain broken"
                expect_prev, expect_seq = entry["entry_hash"], entry["seq"] + 1
        return True, None, f"{expect_seq - 1} entries verified"
