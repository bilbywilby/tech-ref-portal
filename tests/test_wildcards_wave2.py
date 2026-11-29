"""Wave-2 smoke suite: python -m unittest discover tests/ -v"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "lib" / "ultra"))

from wildcards.idempotency import (IdempotencyLedger, AlreadyDone, InFlight)
from wildcards.lease import (LeaseManager, LeaseBusy, LostLease)
from wildcards.circuit import (CircuitBreaker, CircuitOpen, CLOSED, OPEN, HALF_OPEN)
from wildcards.auditchain import AuditChain, GENESIS


class TestIdempotency(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.led = IdempotencyLedger(os.path.join(self.d.name, "idem.db"))

    def tearDown(self):
        self.led.close()
        self.d.cleanup()

    def test_claim_complete_and_duplicate_rejected(self):
        tok = self.led.begin("job-1")
        self.led.complete("job-1", tok, b"out-42")
        with self.assertRaises(AlreadyDone) as cm:
            self.led.begin("job-1")
        self.assertEqual(cm.exception.result, b"out-42")

    def test_concurrent_holder_blocked(self):
        self.led.begin("job-2")
        with self.assertRaises(InFlight):
            self.led.begin("job-2")

    def test_stale_holder_takeover(self):
        clock = {"t": 1000.0}
        led = IdempotencyLedger(os.path.join(self.d.name, "idem2.db"),
                                clock=lambda: clock["t"])
        try:
            tok = led.begin("job-3", ttl=60.0)
            clock["t"] += 120.0                      # holder crashed long ago
            tok2 = led.begin("job-3", ttl=60.0)
            self.assertGreater(tok2, tok)            # fencing token advanced
            with self.assertRaises(InFlight):        # stale token cannot complete
                led.complete("job-3", tok, b"zombie-write")
            led.complete("job-3", tok2, b"fresh-write")
            self.assertEqual(led.get("job-3")["result"], b"fresh-write")
        finally:
            led.close()


class TestLease(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.mgr = LeaseManager(os.path.join(self.d.name, "lease.db"))

    def tearDown(self):
        self.mgr.close()
        self.d.cleanup()

    def test_acquire_release_cycle(self):
        a = self.mgr.acquire("reaper", "worker-a", ttl=60)
        with self.assertRaises(LeaseBusy):
            self.mgr.acquire("reaper", "worker-b", ttl=60)
        self.mgr.release(a)
        b = self.mgr.acquire("reaper", "worker-b", ttl=60)
        self.assertGreater(b.token, a.token)     # fencing token monotonic

    def test_expired_lease_taken_over_with_higher_token(self):
        clock = {"t": 500.0}
        mgr = LeaseManager(os.path.join(self.d.name, "lease2.db"),
                           clock=lambda: clock["t"])
        try:
            a = mgr.acquire("leader", "a", ttl=30.0)
            clock["t"] += 31.0
            b = mgr.acquire("leader", "b", ttl=30.0)
            self.assertGreater(b.token, a.token)
            with self.assertRaises(LostLease):       # dead ex-leader cannot renew
                mgr.renew(a, ttl=30.0)
        finally:
            mgr.close()

    def test_non_owner_release_rejected(self):
        a = self.mgr.acquire("lock", "owner", ttl=60)
        impostor = type(a)("lock", "impostor", 999, 0)
        with self.assertRaises(LostLease):
            self.mgr.release(impostor)


class TestCircuit(unittest.TestCase):
    def test_opens_after_threshold_blocks_then_halfopens(self):
        clock = {"t": 0.0}
        br = CircuitBreaker(failure_threshold=3, cooldown=10.0, clock=lambda: clock["t"])

        def boom():
            raise OSError("flaky")

        for _ in range(3):
            with self.assertRaises(OSError):
                br.call(boom)
        self.assertEqual(br.state, OPEN)
        with self.assertRaises(CircuitOpen):
            br.call(lambda: "should not run")    # open: call never executes fn
        clock["t"] += 11.0                       # cooldown elapsed
        self.assertEqual(br.state, HALF_OPEN)
        br.call(lambda: "probe-ok")              # success closes it
        self.assertEqual(br.state, CLOSED)

    def test_probe_failure_reopens(self):
        clock = {"t": 0.0}
        br = CircuitBreaker(failure_threshold=1, cooldown=5.0, clock=lambda: clock["t"])
        with self.assertRaises(ZeroDivisionError):
            br.call(lambda: 1 / 0)
        self.assertEqual(br.state, OPEN)
        clock["t"] += 6.0
        with self.assertRaises(ZeroDivisionError):   # probe executes...
            br.call(lambda: 1 / 0)                    # ...and fails
        self.assertEqual(br.state, OPEN)              # re-opened


class TestAuditChain(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.chain = AuditChain(os.path.join(self.d.name, "audit.jsonl"))

    def tearDown(self):
        self.d.cleanup()

    def test_append_and_verify_clean(self):
        last_entry = None
        for i in range(5):
            last_entry = self.chain.append("dag.run", {"n": i})
        ok, bad, why = self.chain.verify()
        self.assertTrue(ok, why)
        self.assertNotEqual(self.chain.head(), GENESIS)
        self.assertEqual(self.chain.head(), last_entry["entry_hash"])

    def test_detects_edit(self):
        self.chain.append("a")
        self.chain.append("b")
        path = Path(self.chain.path)
        lines = path.read_text(encoding="utf-8").splitlines()
        tampered = lines[1].replace('"event":"b"', '"event":"EDITED"')
        path.write_text("\n".join([lines[0], tampered]) + "\n", encoding="utf-8")
        ok, bad, why = self.chain.verify()
        self.assertFalse(ok)
        self.assertIn("broken", why)

    def test_detects_deletion(self):
        self.chain.append("a")
        self.chain.append("b")
        self.chain.append("c")
        path = Path(self.chain.path)
        lines = path.read_text(encoding="utf-8").splitlines()
        path.write_text("\n".join([lines[0], lines[2]]) + "\n", encoding="utf-8")
        ok, _, why = self.chain.verify()
        self.assertFalse(ok)

    def test_empty_chain_head_is_genesis(self):
        self.assertEqual(self.chain.head(), GENESIS)


if __name__ == "__main__":
    unittest.main()
