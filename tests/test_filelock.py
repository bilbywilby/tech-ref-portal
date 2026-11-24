"""Unit tests for machine-local file locking."""
import pytest
from core.lib.ultra.wildcards.filelock import file_lock


def test_file_lock_acquires_and_releases(tmp_path):
    lock_file = tmp_path / "test.lock"
    with file_lock(lock_file):
        assert lock_file.exists()
    assert lock_file.exists()
