from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import random
import tempfile
import time
from typing import TypeVar

from .errors import NetworkError, VerificationError

T = TypeVar("T")


@dataclass(frozen=True)
class CacheEntry:
    etag: str | None
    last_modified: str | None
    sha256: str


class JitteredRetryPolicy:
    def __init__(
        self,
        max_attempts: int = 4,
        base_delay_sec: float = 0.25,
        max_delay_sec: float = 5.0,
        jitter_min: float = 0.5,
        jitter_max: float = 1.5,
    ) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be at least 1")
        if base_delay_sec < 0.0 or max_delay_sec < 0.0:
            raise ValueError("delays must be non-negative")
        if jitter_min <= 0.0 or jitter_max < jitter_min:
            raise ValueError("invalid jitter bounds")
        self.max_attempts = max_attempts
        self.base_delay_sec = base_delay_sec
        self.max_delay_sec = max_delay_sec
        self.jitter_min = jitter_min
        self.jitter_max = jitter_max

    def execute(
        self,
        operation: Callable[[], T],
        sleeper: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
    ) -> T:
        rand = rng if rng is not None else random.Random()
        last_exc: Exception | None = None
        for attempt in range(1, self.max_attempts + 1):
            try:
                return operation()
            except Exception as exc:
                last_exc = exc
                if attempt >= self.max_attempts:
                    break
                backoff = min(self.max_delay_sec, self.base_delay_sec * (2 ** (attempt - 1)))
                delay = max(0.0, backoff * rand.uniform(self.jitter_min, self.jitter_max))
                sleeper(delay)
        raise NetworkError(f"operation failed after {self.max_attempts} attempts: {last_exc}") from last_exc


class LocalCacheStore:
    def __init__(self, cache_path: Path) -> None:
        self.cache_path = cache_path
        self._lock_path = cache_path.parent / f".{cache_path.name}.lock"

    def _acquire_lock(self, shared: bool) -> int:
        self._lock_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self._lock_path.parent, 0o700)
        except OSError:
            pass
        fd = os.open(str(self._lock_path), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            os.chmod(fd, 0o600)
        except OSError:
            pass
        fcntl.flock(fd, fcntl.LOCK_SH if shared else fcntl.LOCK_EX)
        return fd

    def _release_lock(self, fd: int) -> None:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)

    def load_all(self) -> dict[str, CacheEntry]:
        if not self.cache_path.exists():
            return {}
        fd = self._acquire_lock(shared=True)
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            return {}
        finally:
            self._release_lock(fd)
        entries: dict[str, CacheEntry] = {}
        if isinstance(raw, dict):
            for key, val in raw.items():
                if isinstance(key, str) and isinstance(val, dict) and isinstance(val.get("sha256"), str):
                    entries[key] = CacheEntry(
                        etag=val.get("etag") if isinstance(val.get("etag"), str) else None,
                        last_modified=(
                            val.get("last_modified") if isinstance(val.get("last_modified"), str) else None
                        ),
                        sha256=val["sha256"],
                    )
        return entries

    def save_all(self, entries: dict[str, CacheEntry]) -> None:
        fd = self._acquire_lock(shared=False)
        try:
            payload = json.dumps(
                {
                    k: {
                        "etag": v.etag,
                        "last_modified": v.last_modified,
                        "sha256": v.sha256,
                    }
                    for k, v in sorted(entries.items())
                },
                indent=2,
                sort_keys=True,
            ).encode("utf-8")
            tmp_fd, tmp_name = tempfile.mkstemp(prefix=".cache_", suffix=".tmp", dir=str(self.cache_path.parent))
            tmp_path = Path(tmp_name)
            try:
                os.fchmod(tmp_fd, 0o600)
                os.write(tmp_fd, payload)
                os.fsync(tmp_fd)
                os.close(tmp_fd)
                tmp_fd = -1
                os.replace(tmp_path, self.cache_path)
            except Exception:
                if tmp_fd >= 0:
                    os.close(tmp_fd)
                if tmp_path.exists():
                    tmp_path.unlink()
                raise
        finally:
            self._release_lock(fd)


def verify_sha256_digest(payload: bytes, expected_hex: str) -> str:
    normalized = expected_hex.strip().lower()
    if len(normalized) != 64 or any(c not in "0123456789abcdef" for c in normalized):
        raise VerificationError(f"invalid SHA-256 hex digest: {expected_hex!r}")
    actual = hashlib.sha256(payload).hexdigest()
    if actual != normalized:
        raise VerificationError(f"SHA-256 mismatch: expected {normalized}, got {actual}")
    return actual


def evaluate_repositories_concurrently(
    urls: list[str],
    fetcher: Callable[[str, CacheEntry | None], tuple[int, str, str | None, str | None]],
    cache_store: LocalCacheStore,
    max_workers: int = 8,
) -> dict[str, str]:
    prior_entries = cache_store.load_all()
    updated_entries = dict(prior_entries)
    results: dict[str, str] = {}

    def _task(url: str) -> tuple[str, CacheEntry]:
        prior = prior_entries.get(url)
        status_code, body_text, etag, last_modified = fetcher(url, prior)
        if status_code == 304 and prior is not None:
            entry = CacheEntry(
                etag=etag if etag is not None else prior.etag,
                last_modified=last_modified if last_modified is not None else prior.last_modified,
                sha256=prior.sha256,
            )
            return url, entry
        digest = hashlib.sha256(body_text.encode("utf-8")).hexdigest()
        return url, CacheEntry(etag=etag, last_modified=last_modified, sha256=digest)

    workers = max(1, min(max_workers, len(urls) or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_task, u) for u in urls]
        for fut in as_completed(futures):
            url, entry = fut.result()
            updated_entries[url] = entry
            results[url] = entry.sha256

    cache_store.save_all(updated_entries)
    return results


class StructuredAuditFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event_obj: dict[str, object] = {
            "event": record.getMessage(),
            "level": record.levelname,
            "logger": record.name,
        }
        for attr in ("repo_url", "status", "fingerprint", "sha256", "error"):
            val = getattr(record, attr, None)
            if val is not None:
                event_obj[attr] = val
        return json.dumps(event_obj, separators=(",", ":"), sort_keys=True)
