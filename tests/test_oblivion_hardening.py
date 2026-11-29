import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

from app.oblivion import OblivionEngine, ValidationError, VersionConflict, make_handler


class TestOblivionHardening(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.tmpdir.name) / "oblivion_test.db")
        self.engine = OblivionEngine(self.db_path)

    def tearDown(self) -> None:
        self.engine.db.close()
        self.tmpdir.cleanup()

    def test_episode_lifecycle_and_chain_integrity(self) -> None:
        opened = self.engine.start_episode("example-svc", "gdpr", req_key="k1")
        self.assertEqual(opened["version"], 1)
        self.assertTrue(self.engine.verify_chain(opened["episode_id"]))

        updated = self.engine.record_outcome(
            opened["episode_id"], "confirmed_deleted", expect_version=1, req_key="k2"
        )
        self.assertEqual(updated["version"], 2)
        self.assertEqual(updated["status"], "confirmed_deleted")
        self.assertTrue(self.engine.verify_chain(opened["episode_id"]))

        with self.assertRaises(VersionConflict):
            self.engine.record_outcome(
                opened["episode_id"], "confirmed_deleted", expect_version=1
            )

    def test_slug_and_status_validation(self) -> None:
        with self.assertRaises(ValidationError):
            self.engine.start_episode("ExampleSvc", "gdpr")

        opened = self.engine.start_episode("example-svc", "gdpr")
        with self.assertRaises(ValidationError):
            self.engine.record_outcome(
                opened["episode_id"], "completed", expect_version=1
            )

    def test_handler_token_auth_check(self) -> None:
        handler_cls = make_handler(self.engine, "secret-token-value")
        self.assertIsNotNone(handler_cls)

    def test_handler_auth_and_episode_endpoints_over_http(self) -> None:
        token = "secret-token-value"
        auth_headers = {
            "X-Oblivion-Token": token,
            "Content-Type": "application/json",
        }
        handler_cls = make_handler(self.engine, token)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                # 1. Missing token rejected
                conn.request("GET", "/episodes")
                resp_unauth = conn.getresponse()
                resp_unauth.read()
                self.assertIn(resp_unauth.status, (401, 403))

                # 2. Wrong token rejected
                conn.request(
                    "GET",
                    "/episodes",
                    headers={"X-Oblivion-Token": "wrong-token"},
                )
                resp_bad = conn.getresponse()
                resp_bad.read()
                self.assertIn(resp_bad.status, (401, 403))

                # 3. Valid token lists episodes via GET /episodes
                conn.request(
                    "GET",
                    "/episodes",
                    headers={"X-Oblivion-Token": token},
                )
                resp_list = conn.getresponse()
                list_body = json.loads(resp_list.read().decode("utf-8"))
                self.assertEqual(resp_list.status, 200)
                self.assertIn("episodes", list_body)

                # 4. Valid token starts episode via POST /episodes/start
                start_payload = json.dumps({
                    "service": "example-svc",
                    "jurisdiction": "gdpr",
                    "req_key": "http-k1",
                })
                conn.request(
                    "POST",
                    "/episodes/start",
                    body=start_payload,
                    headers=auth_headers,
                )
                resp_start = conn.getresponse()
                start_body = json.loads(resp_start.read().decode("utf-8"))
                self.assertIn(resp_start.status, (200, 201))
                episode_id = start_body.get("episode_id") or start_body.get("id")
                self.assertTrue(episode_id)

                # 4b. Replaying POST /episodes/start with same req_key returns same episode
                conn.request(
                    "POST",
                    "/episodes/start",
                    body=start_payload,
                    headers=auth_headers,
                )
                resp_replay_start = conn.getresponse()
                replay_start_body = json.loads(resp_replay_start.read().decode("utf-8"))
                self.assertEqual(resp_replay_start.status, 200)
                replay_id = replay_start_body.get("episode_id") or replay_start_body.get("id")
                self.assertEqual(replay_id, episode_id)

                # 5. Invalid outcome status returns validation error (400/422)
                invalid_outcome_body = json.dumps({
                    "episode_id": episode_id,
                    "status": "completed",
                    "expect_version": 1,
                    "req_key": "http-bad-outcome",
                })
                conn.request(
                    "POST",
                    "/episodes/outcome",
                    body=invalid_outcome_body,
                    headers=auth_headers,
                )
                resp_invalid = conn.getresponse()
                resp_invalid.read()
                self.assertIn(resp_invalid.status, (400, 422))

                # 6. Valid outcome advances episode to version 2
                valid_outcome_body = json.dumps({
                    "episode_id": episode_id,
                    "status": "confirmed_deleted",
                    "expect_version": 1,
                    "req_key": "http-k2",
                })
                conn.request(
                    "POST",
                    "/episodes/outcome",
                    body=valid_outcome_body,
                    headers=auth_headers,
                )
                resp_updated = conn.getresponse()
                updated_body = json.loads(resp_updated.read().decode("utf-8"))
                self.assertEqual(resp_updated.status, 200)
                self.assertEqual(updated_body.get("version"), 2)

                # 6b. Replaying POST /episodes/outcome with same req_key stays idempotent
                conn.request(
                    "POST",
                    "/episodes/outcome",
                    body=valid_outcome_body,
                    headers=auth_headers,
                )
                resp_replay_outcome = conn.getresponse()
                replay_outcome_body = json.loads(resp_replay_outcome.read().decode("utf-8"))
                self.assertEqual(resp_replay_outcome.status, 200)
                self.assertEqual(replay_outcome_body.get("version"), 2)

                # 7. Stale expect_version triggers CAS conflict (409)
                conflict_body = json.dumps({
                    "episode_id": episode_id,
                    "status": "confirmed_deleted",
                    "expect_version": 1,
                    "req_key": "http-conflict",
                })
                conn.request(
                    "POST",
                    "/episodes/outcome",
                    body=conflict_body,
                    headers=auth_headers,
                )
                resp_conflict = conn.getresponse()
                resp_conflict.read()
                self.assertEqual(resp_conflict.status, 409)

                # 8. Alias and email enhancement routes + missing field 400 check
                conn.request(
                    "POST",
                    "/aliases",
                    body=json.dumps({"alias": "ex-svc", "canonical": "example-svc"}),
                    headers=auth_headers,
                )
                resp_alias = conn.getresponse()
                resp_alias.read()
                self.assertEqual(resp_alias.status, 200)

                conn.request(
                    "POST",
                    "/emails/enhance",
                    body=json.dumps({"service": "example-svc", "jurisdiction": "gdpr"}),
                    headers=auth_headers,
                )
                resp_email = conn.getresponse()
                email_body = json.loads(resp_email.read().decode("utf-8"))
                self.assertEqual(resp_email.status, 200)
                self.assertTrue(email_body)

                conn.request(
                    "POST",
                    "/aliases",
                    body=json.dumps({"alias": "missing-canonical"}),
                    headers=auth_headers,
                )
                resp_missing = conn.getresponse()
                resp_missing.read()
                self.assertEqual(resp_missing.status, 400)
            finally:
                conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
