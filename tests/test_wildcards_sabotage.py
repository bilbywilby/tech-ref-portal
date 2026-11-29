import http.client
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core" / "lib" / "ultra"))

from app.oblivion import MAX_BODY_BYTES, OblivionEngine, make_handler
from wildcards.filelock import file_lock
from wildcards.lease import LeaseBusy, LeaseManager


class TestWildcardsAndHandlerSabotage(unittest.TestCase):
    def test_corrupted_meta_sidecar_is_cleaned_up_on_release(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            lock_path = Path(tmpdir) / "resource.lock"
            meta_path = Path(f"{lock_path}.meta")

            with file_lock(lock_path, owner="holder-1", timeout=1.0) as yielded_path:
                self.assertEqual(yielded_path, lock_path)
                self.assertTrue(meta_path.exists())
                meta_path.write_text("{corrupted-json: true", encoding="utf-8")

            self.assertFalse(meta_path.exists())

            with file_lock(lock_path, owner="holder-2", timeout=1.0) as yielded_path2:
                self.assertEqual(yielded_path2, lock_path)
                self.assertTrue(meta_path.exists())
                meta_data = json.loads(meta_path.read_text(encoding="utf-8"))
                self.assertEqual(meta_data.get("owner"), "holder-2")

            self.assertFalse(meta_path.exists())

    def test_concurrent_expired_lease_takeover_monotonic_tokens(self) -> None:
        now = {"t": 100.0}
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "leases.db")
            mgr = LeaseManager(db_path, clock=lambda: now["t"])
            try:
                first = mgr.acquire("job-1", owner="w0", ttl=5.0)
                self.assertEqual(first.token, 1)
            finally:
                mgr.close()

            now["t"] = 106.0
            barrier = threading.Barrier(2)
            acquired_tokens: list[int] = []
            busy_count = 0
            lock = threading.Lock()

            def racer(worker_id: str) -> None:
                nonlocal busy_count
                local_mgr = LeaseManager(db_path, clock=lambda: now["t"])
                try:
                    barrier.wait()
                    lease = local_mgr.acquire("job-1", owner=worker_id, ttl=5.0)
                except LeaseBusy:
                    with lock:
                        busy_count += 1
                finally:
                    local_mgr.close()
                if "lease" in locals():
                    with lock:
                        acquired_tokens.append(lease.token)

            t1 = threading.Thread(target=racer, args=("w1",))
            t2 = threading.Thread(target=racer, args=("w2",))
            t1.start()
            t2.start()
            t1.join(timeout=5)
            t2.join(timeout=5)

            self.assertEqual(len(acquired_tokens), 1)
            self.assertEqual(busy_count, 1)
            self.assertGreater(acquired_tokens[0], first.token)

    def test_handler_malformed_json_and_unknown_routes(self) -> None:
        token = "secret-token-value"
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "oblivion_sabotage.db")
            engine = OblivionEngine(db_path)
            handler_cls = make_handler(engine, token)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    headers = {
                        "X-Oblivion-Token": token,
                        "Content-Type": "application/json",
                    }
                    conn.request("POST", "/episodes/start", body="{bad-json", headers=headers)
                    resp_bad_json = conn.getresponse()
                    bad_body = resp_bad_json.read().decode("utf-8")
                    self.assertEqual(resp_bad_json.status, 400)
                    self.assertNotIn("Traceback", bad_body)

                    for bad_path in ("/", "/ADMIN", "/episodes/start/", "/nonexistent-route"):
                        conn.request("GET", bad_path, headers={"X-Oblivion-Token": token})
                        resp_404 = conn.getresponse()
                        not_found_body = resp_404.read().decode("utf-8")
                        self.assertEqual(resp_404.status, 404)
                        self.assertNotIn("Traceback", not_found_body)
                finally:
                    conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
                engine.db.close()

    def test_handler_oversized_payload_returns_413(self) -> None:
        token = "secret-token-value"
        oversized_len = MAX_BODY_BYTES + 1
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = str(Path(tmpdir) / "oblivion_413.db")
            engine = OblivionEngine(db_path)
            handler_cls = make_handler(engine, token)
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()

            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                try:
                    headers = {
                        "X-Oblivion-Token": token,
                        "Content-Type": "application/json",
                        "Content-Length": str(oversized_len),
                    }
                    conn.putrequest("POST", "/episodes/start")
                    for k, v in headers.items():
                        conn.putheader(k, v)
                    conn.endheaders()

                    chunk_size = 65536
                    remaining = oversized_len
                    while remaining > 0:
                        step = min(chunk_size, remaining)
                        try:
                            conn.send(b"x" * step)
                        except (BrokenPipeError, ConnectionResetError):
                            break
                        remaining -= step

                    resp = conn.getresponse()
                    body = resp.read().decode("utf-8")
                    self.assertEqual(resp.status, 413)
                    self.assertNotIn("Traceback", body)
                finally:
                    conn.close()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)
                engine.db.close()


if __name__ == "__main__":
    unittest.main()
