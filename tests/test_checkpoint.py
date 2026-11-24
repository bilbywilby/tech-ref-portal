"""Unit tests for CheckpointManager and corruption handling."""
import json
import pytest
from core.lib.ultra.wildcards.checkpoint import CheckpointManager, CheckpointError


def test_checkpoint_save_and_load(tmp_path):
    mgr = CheckpointManager(tmp_path)
    mgr.save("task_1", {"status": "running", "n": 42})
    data = mgr.load("task_1")
    assert data == {"status": "running", "n": 42}


def test_rejects_corruption(tmp_path):
    mgr = CheckpointManager(tmp_path)
    path = mgr.save("task_2", {"n": 1})
    
    with open(path, "r", encoding="utf-8") as f:
        envelope = json.load(f)
    
    envelope["payload"]["data"]["n"] = 999
    
    with open(path, "w", encoding="utf-8") as f:
        json.dump(envelope, f)
        
    with pytest.raises(CheckpointError, match="checksum verification failed"):
        mgr.load("task_2")


def test_rejects_malformed_json(tmp_path):
    mgr = CheckpointManager(tmp_path)
    path = mgr.save("task_3", {"n": 10})
    
    with open(path, "w", encoding="utf-8") as f:
        f.write("{ invalid json")
        
    with pytest.raises(CheckpointError, match="Corrupted checkpoint file"):
        mgr.load("task_3")


def test_missing_checkpoint_raises(tmp_path):
    mgr = CheckpointManager(tmp_path)
    with pytest.raises(CheckpointError, match="not found"):
        mgr.load("nonexistent")
