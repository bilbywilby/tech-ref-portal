"""Checkpoint manager with atomic writes, checksum verification, and corruption detection."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, Union


class CheckpointError(Exception):
    """Raised when checkpoint loading fails due to corruption, missing file, or checksum mismatch."""
    pass


class CheckpointManager:
    def __init__(self, storage_dir: Union[str, Path]):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def _get_path(self, name: str) -> Path:
        return self.storage_dir / f"{name}.json"

    def save(self, name: str, data: Dict[str, Any]) -> Path:
        """Atomically save checkpoint data with a SHA-256 checksum."""
        path = self._get_path(name)
        payload = {
            "data": data,
            "version": 1,
        }
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        checksum = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        
        envelope = {
            "payload": payload,
            "checksum": checksum,
        }
        envelope_serialized = json.dumps(envelope, sort_keys=True, separators=(",", ":"))

        fd, temp_path = tempfile.mkstemp(dir=str(self.storage_dir), prefix=".tmp_ckpt_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(envelope_serialized)
            os.replace(temp_path, path)
            os.chmod(path, 0o600)
        except Exception as e:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise CheckpointError(f"Failed to save checkpoint {name}: {e}") from e
        return path

    def load(self, name: str) -> Dict[str, Any]:
        """Load checkpoint data, validating the SHA-256 checksum."""
        path = self._get_path(name)
        if not path.exists():
            raise CheckpointError(f"Checkpoint {name} not found at {path}")
        
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
            envelope = json.loads(content)
            
            if "payload" not in envelope or "checksum" not in envelope:
                raise CheckpointError("Invalid checkpoint envelope format")
            
            payload = envelope["payload"]
            expected_checksum = envelope["checksum"]
            
            serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            actual_checksum = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
            
            if actual_checksum != expected_checksum:
                raise CheckpointError("Checkpoint checksum verification failed (data corrupted)")
            
            return payload["data"]
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            raise CheckpointError(f"Corrupted checkpoint file {name}: {e}") from e
        except CheckpointError:
            raise
        except Exception as e:
            raise CheckpointError(f"Failed to load checkpoint {name}: {e}") from e

Checkpointer = CheckpointManager

def fingerprint(inputs) -> str:
    import hashlib
    import json
    payload = json.dumps(inputs, sort_keys=True, default=str, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()
