"""Unit tests for CheckpointManager and corruption handling."""
import json
import pytest
from core.lib.ultra.wildcards.checkpoint import (
    CheckpointError,
    CheckpointManager,
    fingerprint,
)


def test_checkpoint_save_and_load(tmp_path):
    mgr = CheckpointManager(tmp_path)
    state = {"status": "running", "n": 42}
    fp = fingerprint({"job": "task_1"})
    mgr.save("task_1", state, fp=fp, step=3)
    loaded = mgr.load("task_1", fp=fp)
    assert loaded == (3, state)


def test_rejects_corruption(tmp_path):
    mgr = CheckpointManager(tmp_path)
    fp = fingerprint({"job": "task_2"})
    path = mgr.save("task_2", {"n": 1}, fp=fp)

    envelope = json.loads(path.read_text(encoding="utf-8"))
    envelope["state"]["n"] = 999
    path.write_text(json.dumps(envelope), encoding="utf-8")

    with pytest.raises(CheckpointError, match="Checksum mismatch"):
        mgr.load("task_2", fp=fp)


def test_rejects_malformed_json(tmp_path):
    mgr = CheckpointManager(tmp_path)
    fp = fingerprint({"job": "task_3"})
    path = mgr.save("task_3", {"n": 10}, fp=fp)
    path.write_text("{ invalid json", encoding="utf-8")

    with pytest.raises(CheckpointError, match="Corrupted checkpoint JSON"):
        mgr.load("task_3", fp=fp)


def test_missing_checkpoint_returns_none(tmp_path):
    mgr = CheckpointManager(tmp_path)
    assert mgr.load("nonexistent") is None
