"""Machine-local file locking utility using non-blocking fcntl.flock with timeout."""

import fcntl
import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Union


class FileLockError(Exception):
    """Raised when file locking fails."""


class LockBusy(FileLockError):
    """Raised when a lock cannot be acquired before the timeout expires."""


def _write_meta(meta_path: Path, owner: Optional[str]) -> None:
    payload = {
        "owner": owner,
        "pid": os.getpid(),
    }
    tmp_path = meta_path.with_name(f".{meta_path.name}.{os.getpid()}.tmp")
    fd = os.open(str(tmp_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, json.dumps(payload).encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp_path, meta_path)


def _remove_meta(meta_path: Path) -> None:
    try:
        meta_path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


@contextmanager
def file_lock(
    lock_path: Union[str, Path],
    owner: Optional[str] = None,
    exclusive: bool = True,
    timeout: float = 5.0,
    poll_interval: float = 0.01,
):
    """Context manager for machine-local file locking with fcntl and timeout."""
    path = Path(lock_path)
    meta_path = Path(f"{path}.meta")
    path.parent.mkdir(parents=True, exist_ok=True)

    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
    base_flag = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    deadline = time.monotonic() + max(0.0, float(timeout))

    try:
        while True:
            try:
                fcntl.flock(fd, base_flag | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno in (errno_eagain := getattr(os, "EAGAIN", 11), getattr(os, "EACCES", 13)):
                    if time.monotonic() >= deadline:
                        raise LockBusy(f"Timed out waiting for lock on {path} (owner={owner!r})") from exc
                    remaining = deadline - time.monotonic()
                    time.sleep(min(poll_interval, max(0.0, remaining)))
                    continue
                raise FileLockError(f"Failed to acquire lock on {path}: {exc}") from exc

        _write_meta(meta_path, owner)
        try:
            yield path
        finally:
            _remove_meta(meta_path)
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
