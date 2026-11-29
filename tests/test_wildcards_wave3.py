import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "lib" / "ultra"))
from wildcards.filelock import file_lock, FileLockError
from wildcards.checkpoint import Checkpointer, CheckpointError, fingerprint

class TestFileLock(unittest.TestCase):
    def test_kernel_arbitration_releases_on_close(self):
        with tempfile.TemporaryDirectory() as d:
            lp = os.path.join(d, "job.lock")
            with file_lock(lp, "a", timeout=1):
                with self.assertRaises(FileLockError):
                    with file_lock(lp, "b", timeout=0.1):
                        pass
            with file_lock(lp, "b", timeout=1):   # freed after holder exits
                pass

    def test_meta_sidecar_is_diagnostic_only(self):
        with tempfile.TemporaryDirectory() as d:
            lp = os.path.join(d, "job.lock")
            with file_lock(lp, "worker-9", timeout=1):
                self.assertIn("worker-9", open(lp + ".meta").read())

class TestCheckpoint(unittest.TestCase):
    def test_roundtrip_and_resume_step(self):
        with tempfile.TemporaryDirectory() as d:
            ck = Checkpointer(d)
            fp = fingerprint(["a", "b"])
            ck.save("job", {"seen": 3}, fp, step=7)
            self.assertEqual(ck.load("job", fp), (7, {"seen": 3}))

    def test_rejects_changed_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            ck = Checkpointer(d)
            ck.save("job", {}, fingerprint(["a"]), step=1)
            with self.assertRaises(CheckpointError):
                ck.load("job", fingerprint(["a", "CHANGED"]))

    def test_rejects_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            ck = Checkpointer(d)
            fp = fingerprint(["x"])
            ck.save("job", {"n": 1}, fp)
            p = os.path.join(d, "job.ckpt.json")
            doc = open(p).read().replace('"n": 1', '"n": 2')
            open(p, "w").write(doc)
            with self.assertRaises(CheckpointError):
                ck.load("job", fp)

    def test_invalidate(self):
        with tempfile.TemporaryDirectory() as d:
            ck = Checkpointer(d)
            fp = fingerprint(["x"])
            ck.save("j", {}, fp)
            ck.invalidate("j")
            self.assertIsNone(ck.load("j", fp))

if __name__ == "__main__":
    unittest.main()
