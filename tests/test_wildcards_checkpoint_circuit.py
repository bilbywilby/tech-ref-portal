import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "lib" / "ultra"))

from wildcards.checkpoint import CheckpointError, CheckpointManager, Checkpointer, fingerprint
from wildcards.circuit import CircuitBreaker, CLOSED, HALF_OPEN, OPEN


class TestCheckpointAndCircuitHardening(unittest.TestCase):
    def test_checkpoint_alias_permissions_and_fingerprint(self) -> None:
        self.assertIs(Checkpointer, CheckpointManager)
        fp1 = fingerprint({"step": "extract", "items": [1, 2, 3]})
        fp2 = fingerprint({"items": [1, 2, 3], "step": "extract"})
        fp_diff = fingerprint({"step": "extract", "items": [1, 2, 4]})
        self.assertEqual(fp1, fp2)
        self.assertNotEqual(fp1, fp_diff)

        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = Checkpointer(tmpdir)
            mgr.save("dag-step", {"count": 42}, fp1)
            ckpt_path = Path(tmpdir) / "dag-step.ckpt.json"
            self.assertTrue(ckpt_path.exists())
            mode = stat.S_IMODE(os.stat(ckpt_path).st_mode)
            self.assertEqual(mode, 0o600)

            loaded = mgr.load("dag-step", fp1)
            payload = loaded[-1] if isinstance(loaded, tuple) else loaded
            self.assertEqual(payload, {"count": 42})

            with self.assertRaises(CheckpointError):
                mgr.load("dag-step", fp_diff)

            mgr.invalidate("dag-step")
            self.assertFalse(ckpt_path.exists())

    def test_circuit_breaker_dynamic_half_open_before_call(self) -> None:
        now = {"t": 100.0}
        breaker = CircuitBreaker(
            failure_threshold=2,
            cooldown=10.0,
            clock=lambda: now["t"],
        )

        def boom() -> None:
            raise RuntimeError("upstream down")

        for _ in range(2):
            with self.assertRaises(RuntimeError):
                breaker.call(boom)

        self.assertEqual(breaker.state, OPEN)

        now["t"] += 5.0
        self.assertEqual(breaker.state, OPEN)

        now["t"] += 5.0
        self.assertEqual(breaker.state, HALF_OPEN)

        recovered = breaker.call(lambda: "ok")
        self.assertEqual(recovered, "ok")
        self.assertEqual(breaker.state, CLOSED)


if __name__ == "__main__":
    unittest.main()
