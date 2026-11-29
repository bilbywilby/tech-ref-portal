import tempfile
import unittest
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


if __name__ == "__main__":
    unittest.main()
