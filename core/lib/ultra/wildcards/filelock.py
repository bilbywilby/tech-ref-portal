"""Machine-local file locking utility using fcntl.flock."""
import fcntl
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Union


class FileLockError(Exception):
    """Raised when file locking fails."""
    pass


@contextmanager
def file_lock(lock_path: Union[str, Path], exclusive: bool = True, timeout: float = 5.0):
    """Context manager for machine-local file locking with fcntl."""
    path = Path(lock_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = os.O_RDWR | os.O_CREAT
    flags = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
    
    fd = os.open(str(path), mode, 0o600)
    try:
        fcntl.flock(fd, flags)
        yield path
    except OSError as e:
        raise FileLockError(f"Failed to acquire lock on {path}: {e}") from e
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
