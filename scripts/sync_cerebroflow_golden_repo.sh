#!/usr/bin/env sh
set -eu
umask 077

ROOT_DIR="${1:-$HOME/tech-ref-portal}"
TARGET_DIR="$ROOT_DIR/packages/cerebroflow-golden-repo"
SRC_DIR="$TARGET_DIR/cerebroflow_golden"
TEST_DIR="$TARGET_DIR/tests"

mkdir -p "$SRC_DIR" "$TEST_DIR"

cat << 'INNER' > "$SRC_DIR/__init__.py"
from __future__ import annotations

__all__ = [
    "PipelineError",
    "ConfigError",
    "NetworkError",
    "VerificationError",
    "SchemaError",
    "DeploymentError",
    "StructuredAuditFormatter",
    "JitteredRetryPolicy",
    "CacheEntry",
    "LocalCacheStore",
    "verify_sha256_digest",
    "evaluate_repositories_concurrently",
]
INNER

cat << 'INNER' > "$SRC_DIR/errors.py"
from __future__ import annotations


class PipelineError(Exception):
    """Base error for CerebroFlow Golden Repository pipeline failures."""


class ConfigError(PipelineError):
    """Raised when repository or plugin configuration is invalid."""


class NetworkError(PipelineError):
    """Raised when remote transport or retries fail."""


class VerificationError(PipelineError):
    """Raised when cryptographic digests or signatures fail verification."""


class SchemaError(PipelineError):
    """Raised when payload or manifest validation fails."""


class DeploymentError(PipelineError):
    """Raised when downstream export or deployment steps fail."""
INNER

cat << 'INNER' > "$SRC_DIR/audit_and_transport.py"
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import random
import tempfile
from typing import Callable, Iterable, Sequence

from .errors import NetworkError, VerificationError


class StructuredAuditFormatter(logging.Formatter):
    """Formats audit log records as single-line JSONL entries."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
        }
        if hasattr(record, "repo_url"):
            payload["repo_url"] = getattr(record, "repo_url")
        if hasattr(record, "status"):
            payload["status"] = getattr(record, "status")
        return json.dumps(payload, sort_keys=True)


@dataclass(frozen=True)
class JitteredRetryPolicy:
    max_attempts: int = 3
    base_delay_sec: float = 0.05
    max_delay_sec: float = 1.0
    jitter_min: float = 0.5
    jitter_max: float = 1.5

    def __post_init__(self) -> None:
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.base_delay_sec < 0 or self.max_delay_sec < 0:
            raise ValueError("delays must be non-negative")
        if self.jitter_min <= 0 or self.jitter_max < self.jitter_min:
            raise ValueError("invalid jitter bounds")

    def compute_delay(self, attempt_index: int, rng: random.Random | None = None) -> float:
        generator = rng if rng is not None else random
        raw_backoff = min(self.max_delay_sec, self.base_delay_sec * (2 ** max(0, attempt_index)))
        jitter = generator.uniform(self.jitter_min, self.jitter_max)
        return max(0.0, raw_backoff * jitter)

    def execute(
        self,
        op: Callable[[], str],
        sleeper: Callable[[float], None],
        rng: random.Random | None = None,
    ) -> str:
        last_exc: Exception | None = None
        for attempt in range(self.max_attempts):
            try:
                return op()
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                if attempt + 1 >= self.max_attempts:
                    break
                sleeper(self.compute_delay(attempt, rng=rng))
        raise NetworkError(f"Operation failed after {self.max_attempts} attempts") from last_exc


@dataclass(frozen=True)
class CacheEntry:
    etag: str | None
    last_modified: str | None
    sha256: str
    payload: str


class LocalCacheStore:
    """Atomic JSON-backed local cache supporting conditional 304 revalidation."""

    def __init__(self, cache_file: Path) -> None:
        self.cache_file = cache_file
        self.cache_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)

    def load_all(self) -> dict[str, CacheEntry]:
        if not self.cache_file.exists():
            return {}
        raw = json.loads(self.cache_file.read_text(encoding="utf-8"))
        entries: dict[str, CacheEntry] = {}
        for key, val in raw.items():
            entries[key] = CacheEntry(
                etag=val.get("etag"),
                last_modified=val.get("last_modified"),
                sha256=val["sha256"],
                payload=val["payload"],
            )
        return entries

    def save_entry(self, url: str, entry: CacheEntry) -> None:
        current = self.load_all()
        current[url] = entry
        serialized = {
            k: {
                "etag": v.etag,
                "last_modified": v.last_modified,
                "sha256": v.sha256,
                "payload": v.payload,
            }
            for k, v in sorted(current.items())
        }
        fd, tmp_name = tempfile.mkstemp(prefix=".cache.", suffix=".tmp", dir=str(self.cache_file.parent))
        tmp_path = Path(tmp_name)
        try:
            with open(fd, "w", encoding="utf-8") as handle:
                json.dump(serialized, handle, indent=2, sort_keys=True)
                handle.write("\n")
            tmp_path.chmod(0o600)
            tmp_path.replace(self.cache_file)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def verify_sha256_digest(data: bytes, expected_hex: str) -> str:
    actual_hex = hashlib.sha256(data).hexdigest().lower()
    normalized_expected = expected_hex.strip().lower()
    if actual_hex != normalized_expected:
        raise VerificationError(f"SHA-256 mismatch: expected {normalized_expected}, got {actual_hex}")
    return actual_hex


def evaluate_repositories_concurrently(
    repo_urls: Sequence[str],
    fetcher: Callable[[str, CacheEntry | None], tuple[int, str, str | None, str | None]],
    cache_store: LocalCacheStore,
    max_workers: int = 16,
) -> dict[str, str]:
    """Fetches and verifies repository payloads concurrently using a bounded worker pool."""
    bounded_workers = max(1, min(max_workers, 16))
    cached = cache_store.load_all()
    results: dict[str, str] = {}

    def _run_one(url: str) -> tuple[str, str, CacheEntry | None]:
        prior = cached.get(url)
        status_code, body, etag, last_modified = fetcher(url, prior)
        if status_code == 304 and prior is not None:
            digest = verify_sha256_digest(prior.payload.encode("utf-8"), prior.sha256)
            return url, digest, None
        if status_code != 200:
            raise NetworkError(f"Unexpected HTTP status {status_code} for {url}")
        encoded = body.encode("utf-8")
        digest = hashlib.sha256(encoded).hexdigest()
        new_entry = CacheEntry(
            etag=etag or (prior.etag if prior else None),
            last_modified=last_modified or (prior.last_modified if prior else None),
            sha256=digest,
            payload=body,
        )
        return url, digest, new_entry

    with ThreadPoolExecutor(max_workers=bounded_workers) as pool:
        futures = {pool.submit(_run_one, url): url for url in repo_urls}
        for future in as_completed(futures):
            url, digest, new_entry = future.result()
            results[url] = digest
            if new_entry is not None:
                cache_store.save_entry(url, new_entry)

    return results
INNER

cat << 'INNER' > "$TEST_DIR/test_golden_repo_pipeline.py"
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import random
import tempfile
import unittest

from cerebroflow_golden.audit_and_transport import (
    CacheEntry,
    JitteredRetryPolicy,
    LocalCacheStore,
    StructuredAuditFormatter,
    evaluate_repositories_concurrently,
    verify_sha256_digest,
)
from cerebroflow_golden.errors import NetworkError, VerificationError


class GoldenRepoPipelineTests(unittest.TestCase):
    def test_jittered_retry_succeeds_after_transient_failures(self) -> None:
        policy = JitteredRetryPolicy(max_attempts=3, base_delay_sec=0.1, jitter_min=0.5, jitter_max=1.5)
        delays: list[float] = []
        calls = {"count": 0}

        def _op() -> str:
            calls["count"] += 1
            if calls["count"] < 3:
                raise RuntimeError("transient outage")
            return "ok"

        out = policy.execute(_op, sleeper=delays.append, rng=random.Random(42))
        self.assertEqual(out, "ok")
        self.assertEqual(len(delays), 2)
        for d in delays:
            self.assertGreater(d, 0.0)

    def test_jittered_retry_raises_network_error_when_exhausted(self) -> None:
        policy = JitteredRetryPolicy(max_attempts=2, base_delay_sec=0.01)
        with self.assertRaises(NetworkError):
            policy.execute(lambda: (_ for _ in ()).throw(TimeoutError("down")), sleeper=lambda _: None)

    def test_local_cache_304_revalidation_and_digest_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalCacheStore(Path(tmp) / "cache.json")
            urls = ["https://fdroid.example.org/repo/index-v1.json"]

            def _fetcher_200(url: str, prior: CacheEntry | None) -> tuple[int, str, str | None, str | None]:
                self.assertIsNone(prior)
                return 200, '{"version": 1}', '"etag-1"', "Sun, 29 Nov 2026 09:00:00 GMT"

            first = evaluate_repositories_concurrently(urls, _fetcher_200, store, max_workers=16)
            expected_digest = hashlib.sha256(b'{"version": 1}').hexdigest()
            self.assertEqual(first[urls[0]], expected_digest)

            def _fetcher_304(url: str, prior: CacheEntry | None) -> tuple[int, str, str | None, str | None]:
                self.assertIsNotNone(prior)
                assert prior is not None
                self.assertEqual(prior.etag, '"etag-1"')
                return 304, "", prior.etag, prior.last_modified

            second = evaluate_repositories_concurrently(urls, _fetcher_304, store, max_workers=16)
            self.assertEqual(second[urls[0]], expected_digest)

    def test_verify_sha256_digest_fails_closed_on_tampered_payload(self) -> None:
        with self.assertRaises(VerificationError):
            verify_sha256_digest(b"tampered", "0" * 64)

    def test_structured_audit_formatter_outputs_valid_jsonl(self) -> None:
        formatter = StructuredAuditFormatter()
        record = logging.LogRecord(
            name="cerebroflow.golden",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="repo_verified",
            args=(),
            exc_info=None,
        )
        record.repo_url = "https://fdroid.example.org/repo"
        record.status = "verified"
        parsed = json.loads(formatter.format(record))
        self.assertEqual(parsed["event"], "repo_verified")
        self.assertEqual(parsed["repo_url"], "https://fdroid.example.org/repo")
        self.assertEqual(parsed["status"], "verified")


if __name__ == "__main__":
    unittest.main()
INNER

chmod 0700 "$ROOT_DIR/scripts/sync_cerebroflow_golden_repo.sh"
PYTHONPATH="$TARGET_DIR" python3 -m unittest discover -s "$TEST_DIR" -v
