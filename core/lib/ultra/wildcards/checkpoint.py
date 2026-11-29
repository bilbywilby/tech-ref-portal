"""Atomic checkpoint storage with SHA-256 integrity and input fingerprinting."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any, Optional, Tuple, Union


class CheckpointError(Exception):
    """Raised when a checkpoint is corrupted, invalid, or mismatched."""


def fingerprint(inputs: Any) -> str:
    """Return a deterministic SHA-256 hex digest for JSON-serializable inputs."""
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class Checkpointer:
    """Stores and verifies atomic JSON checkpoints per job name."""

    def __init__(self, directory: Union[str, Path]) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path_for(self, name: str) -> Path:
        return self.directory / f"{name}.ckpt.json"

    def save(
        self,
        name: str,
        state: dict[str, Any],
        fp: str,
        step: Optional[int] = None,
    ) -> Path:
        target = self._path_for(name)
        state_bytes = json.dumps(state, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        payload = {
            "name": name,
            "step": step,
            "fingerprint": fp,
            "state": state,
            "sha256": hashlib.sha256(state_bytes).hexdigest(),
        }
        serialized = json.dumps(payload, indent=2).encode("utf-8")

        fd, tmp_name = tempfile.mkstemp(dir=str(self.directory), prefix=f".{name}.", suffix=".tmp")
        try:
            os.fchmod(fd, 0o600)
            os.write(fd, serialized)
            os.fsync(fd)
            os.close(fd)
            os.replace(tmp_name, target)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
            raise
        return target

    def load(self, name: str, fp: Optional[str] = None) -> Optional[Tuple[Optional[int], dict[str, Any]]]:
        target = self._path_for(name)
        if not target.exists():
            return None

        try:
            doc = json.loads(target.read_text(encoding="utf-8"))
        except Exception as exc:
            raise CheckpointError(f"Corrupted checkpoint JSON for '{name}': {exc}") from exc

        if not isinstance(doc, dict) or "state" not in doc or "sha256" not in doc:
            raise CheckpointError(f"Malformed checkpoint structure for '{name}'")

        state = doc["state"]
        expected_hash = doc.get("sha256")
        if not isinstance(state, dict) or not isinstance(expected_hash, str):
            raise CheckpointError(f"Invalid checkpoint fields for '{name}'")

        state_bytes = json.dumps(state, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        actual_hash = hashlib.sha256(state_bytes).hexdigest()
        if actual_hash != expected_hash:
            raise CheckpointError(f"Checksum mismatch in checkpoint '{name}'")

        if fp is not None and doc.get("fingerprint") != fp:
            raise CheckpointError(f"Input fingerprint mismatch for checkpoint '{name}'")

        return doc.get("step"), state

    def invalidate(self, name: str) -> None:
        target = self._path_for(name)
        if target.exists():
            target.unlink()


CheckpointManager = Checkpointer
