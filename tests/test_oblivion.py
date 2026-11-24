"""OBLIVION-lite engine tests: chain integrity, CAS, templates, idempotency."""
import json, sqlite3, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from oblivion import OblivionEngine, VersionConflict, ValidationError, render_email

class TestOblivion(unittest.TestCase):
    def setUp(self):
        self.eng = OblivionEngine(tempfile.mktemp(suffix=".db"))

    def test_start_and_cas_conflict(self):
        ep = self.eng.start_episode("acme_corp", "gdpr", req_key="rk1")
        self.assertEqual(ep["status"], "opened")
        self.eng.record_outcome(ep["episode_id"], "emailed", expect_version=1)
        with self.assertRaises(VersionConflict):
            self.eng.record_outcome(ep["episode_id"], "declined", expect_version=1)

    def test_idempotent_retry_returns_same_result(self):
        ep1 = self.eng.start_episode("acme_corp", "gdpr", req_key="rk2")
        ep2 = self.eng.start_episode("acme_corp", "gdpr", req_key="rk2")
        self.assertEqual(ep1["episode_id"], ep2["episode_id"])

    def test_chain_detects_tampering(self):
        ep = self.eng.start_episode("acme_corp", "gdpr")
        self.eng.record_outcome(ep["episode_id"], "confirmed_deleted", expect_version=1)
        self.assertTrue(self.eng.verify_chain(ep["episode_id"]))
        # tamper: rewrite a recorded status directly in SQLite
        db = self.eng.db
        db.execute("UPDATE events SET data=? WHERE episode_id=? AND kind='outcome_recorded'",
                   (json.dumps({"status": "declined", "version": 2}), ep["episode_id"]))
        self.assertFalse(self.eng.verify_chain(ep["episode_id"]))

    def test_alias_resolution(self):
        self.eng.add_alias("acme_data_ltd", "acme_corp")
        ep = self.eng.start_episode("acme_data_ltd", "ccpa")
        self.assertEqual(ep["service"], "acme_corp")

    def test_email_templates_cite_statutes(self):
        g = render_email("acme_corp", "gdpr", "ref1")
        c = render_email("acme_corp", "ccpa", "ref1")
        self.assertIn("Article 17", g["body"]); self.assertIn("one month", g["body"])
        self.assertIn("1798.105", c["body"]); self.assertIn("45 days", c["body"])
        with self.assertRaises(ValidationError):
            render_email("acme_corp", "hipaa", "ref1")

if __name__ == "__main__":
    unittest.main()
