from __future__ import annotations

import hashlib
import io
import json
import logging
from pathlib import Path
import random
import stat
import tempfile
import unittest
from unittest.mock import patch

from cerebroflow_golden.audit_and_transport import (
    CacheEntry,
    JitteredRetryPolicy,
    LocalCacheStore,
    StructuredAuditFormatter,
    evaluate_repositories_concurrently,
    verify_sha256_digest,
)
from cerebroflow_golden.cli import run_cli
from cerebroflow_golden.errors import ConfigError, DeploymentError, NetworkError, SchemaError, VerificationError
from cerebroflow_golden.plugins import BasePlugin, ManifestAuditPlugin, discover_plugins
from cerebroflow_golden.verification_and_schema import (
    extract_der_cert_fingerprints,
    validate_manifest_schema,
    verify_certificate_fingerprints,
)


def _sample_der_bytes(seed_byte: int = 0x11) -> bytes:
    try:
        import datetime
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, f"test-{seed_byte:02x}.example.org")]
        )
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .sign(key, hashes.SHA256())
        )
        return cert.public_bytes(serialization.Encoding.DER)
    except ImportError:
        return b"\x30\x82\x01\x0a\x02\x82\x01\x01\x00" + (bytes([seed_byte]) * 3)


class GoldenRepoPipelineTests(unittest.TestCase):
    def test_jittered_retry_succeeds_after_transient_failures(self) -> None:
        policy = JitteredRetryPolicy(max_attempts=3, base_delay_sec=0.1, jitter_min=0.5, jitter_max=1.5)
        delays: list[float] = []
        calls = {"count": 0}

        def _op() -> str:
            calls["count"] += 1
            if calls["count"] < 3:
                raise RuntimeError("transient outage")
            return "ok"

        out = policy.execute(_op, sleeper=delays.append, rng=random.Random(42))
        self.assertEqual(out, "ok")
        self.assertEqual(len(delays), 2)
        for d in delays:
            self.assertGreater(d, 0.0)

    def test_jittered_retry_jitter_bounds(self) -> None:
        policy = JitteredRetryPolicy(max_attempts=4, base_delay_sec=0.25, jitter_min=0.5, jitter_max=1.5)
        delays: list[float] = []
        calls = {"count": 0}

        def _flaky() -> str:
            calls["count"] += 1
            if calls["count"] < 4:
                raise TimeoutError("temporary timeout")
            return "recovered"

        result = policy.execute(_flaky, sleeper=delays.append, rng=random.Random(123))
        self.assertEqual(result, "recovered")
        self.assertEqual(len(delays), 3)
        for idx, d in enumerate(delays):
            exp_factor = 2 ** idx
            self.assertGreaterEqual(d, 0.25 * exp_factor * 0.5)
            self.assertLessEqual(d, 0.25 * exp_factor * 1.5)

    def test_jittered_retry_raises_network_error_when_exhausted(self) -> None:
        policy = JitteredRetryPolicy(max_attempts=2, base_delay_sec=0.01)
        with self.assertRaises(NetworkError):
            policy.execute(lambda: (_ for _ in ()).throw(TimeoutError("down")), sleeper=lambda _: None)

    def test_empty_urls_batch_and_retry_policy_validation(self) -> None:
        with self.assertRaises(ValueError):
            JitteredRetryPolicy(max_attempts=0)
        with self.assertRaises(ValueError):
            JitteredRetryPolicy(base_delay_sec=-0.1)
        with self.assertRaises(ValueError):
            JitteredRetryPolicy(jitter_min=1.5, jitter_max=1.0)

        with tempfile.TemporaryDirectory() as tmp:
            cache_file = Path(tmp) / "cache.json"
            store = LocalCacheStore(cache_file)
            res = evaluate_repositories_concurrently([], lambda _u, _p: (200, "", None, None), store)
            self.assertEqual(res, {})
            self.assertTrue(cache_file.is_file())
            self.assertEqual(json.loads(cache_file.read_text(encoding="utf-8")), {})

    def test_local_cache_304_revalidation_and_digest_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalCacheStore(Path(tmp) / "cache.json")
            urls = ["https://fdroid.example.org/repo/index-v1.json"]

            def _fetcher_200(url: str, prior: CacheEntry | None) -> tuple[int, str, str | None, str | None]:
                self.assertIsNone(prior)
                return 200, '{"version": 1}', '"etag-1"', "Sun, 29 Nov 2026 09:00:00 GMT"

            first = evaluate_repositories_concurrently(urls, _fetcher_200, store, max_workers=16)
            expected_digest = hashlib.sha256(b'{"version": 1}').hexdigest()
            self.assertEqual(first[urls[0]], expected_digest)

            def _fetcher_304(url: str, prior: CacheEntry | None) -> tuple[int, str, str | None, str | None]:
                self.assertIsNotNone(prior)
                assert prior is not None
                self.assertEqual(prior.etag, '"etag-1"')
                return 304, "", prior.etag, prior.last_modified

            second = evaluate_repositories_concurrently(urls, _fetcher_304, store, max_workers=16)
            self.assertEqual(second[urls[0]], expected_digest)

    def test_local_cache_atomic_write_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_file = Path(tmp) / "nested" / "cache.json"
            store = LocalCacheStore(cache_file)
            store.save_all({"https://fdroid.example.org/repo": CacheEntry('"e1"', None, "a" * 64)})
            self.assertTrue(cache_file.is_file())
            self.assertEqual(stat.S_IMODE(cache_file.parent.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(cache_file.stat().st_mode), 0o600)
            leftovers = [p for p in cache_file.parent.iterdir() if p.name.startswith(".cache_")]
            self.assertEqual(leftovers, [])

    def test_local_cache_corrupt_json_and_304_header_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_file = Path(tmp) / "cache.json"
            cache_file.write_text("[not-a-dict]", encoding="utf-8")
            store = LocalCacheStore(cache_file)
            self.assertEqual(store.load_all(), {})

            digest = "b" * 64
            store.save_all({"https://fdroid.example.org/repo": CacheEntry('"etag-keep"', "Mon, 30 Nov 2026", digest)})
            out = evaluate_repositories_concurrently(
                ["https://fdroid.example.org/repo"],
                lambda _u, _p: (304, "", None, None),
                store,
            )
            self.assertEqual(out["https://fdroid.example.org/repo"], digest)
            reloaded = store.load_all()["https://fdroid.example.org/repo"]
            self.assertEqual(reloaded.etag, '"etag-keep"')
            self.assertEqual(reloaded.last_modified, "Mon, 30 Nov 2026")

    def test_evaluate_repositories_304_without_prior_entry_and_worker_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = LocalCacheStore(Path(tmp) / "cache.json")
            out = evaluate_repositories_concurrently(
                ["https://fdroid.example.org/cold"],
                lambda _u, prior: (304, '{"cold":true}', '"cold-etag"', None) if prior is None else (304, "", None, None),
                store,
            )
            self.assertEqual(out["https://fdroid.example.org/cold"], hashlib.sha256(b'{"cold":true}').hexdigest())

            def _failing_fetcher(url: str, _prior: CacheEntry | None) -> tuple[int, str, str | None, str | None]:
                if url.endswith("/bad"):
                    raise RuntimeError("upstream reset")
                return 200, '{"ok":1}', None, None

            with self.assertRaises(RuntimeError):
                evaluate_repositories_concurrently(
                    ["https://fdroid.example.org/good", "https://fdroid.example.org/bad"],
                    _failing_fetcher,
                    store,
                    max_workers=2,
                )

    def test_verify_sha256_digest_fails_closed_on_tampered_payload(self) -> None:
        with self.assertRaises(VerificationError):
            verify_sha256_digest(b"tampered", "0" * 64)

    def test_structured_audit_formatter_outputs_valid_jsonl(self) -> None:
        formatter = StructuredAuditFormatter()
        record = logging.LogRecord(
            name="cerebroflow.golden",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="repo_verified",
            args=(),
            exc_info=None,
        )
        record.repo_url = "https://fdroid.example.org/repo"
        record.status = "verified"
        parsed = json.loads(formatter.format(record))
        self.assertEqual(parsed["event"], "repo_verified")
        self.assertEqual(parsed["repo_url"], "https://fdroid.example.org/repo")
        self.assertEqual(parsed["status"], "verified")

    def test_certificate_fingerprint_verification_and_failure(self) -> None:
        der_bytes = _sample_der_bytes(0xab)
        fps = extract_der_cert_fingerprints(der_bytes)
        self.assertEqual(len(fps), 1)
        matched = verify_certificate_fingerprints(der_bytes, [fps[0]])
        self.assertEqual(matched, fps[0])

        with self.assertRaises(VerificationError):
            verify_certificate_fingerprints(der_bytes, ["f" * 64])

    def test_manifest_and_der_edge_cases(self) -> None:
        for invalid_json in (
            "{bad-json",
            "[]",
            json.dumps({"version": 1, "repo_url": "", "sha256": "a" * 64, "fingerprints": ["b" * 64]}),
            json.dumps({"version": 1, "repo_url": "https://example.org", "sha256": "xyz", "fingerprints": ["b" * 64]}),
            json.dumps({"version": 1, "repo_url": "https://example.org", "sha256": "a" * 64, "fingerprints": []}),
        ):
            with self.assertRaises(SchemaError):
                validate_manifest_schema(invalid_json)

        with self.assertRaises(VerificationError):
            extract_der_cert_fingerprints(b"")

    def test_manifest_schema_validation_accepts_valid_and_rejects_invalid(self) -> None:
        valid_manifest = json.dumps(
            {
                "version": 1,
                "repo_url": "https://fdroid.example.org/repo",
                "sha256": "a" * 64,
                "fingerprints": ["b" * 64],
            }
        )
        parsed = validate_manifest_schema(valid_manifest)
        self.assertEqual(parsed["version"], 1)

        with self.assertRaises(SchemaError):
            validate_manifest_schema('{"version": 0}')

    def test_fallback_schema_path_raises_schema_error(self) -> None:
        from cerebroflow_golden import verification_and_schema as _vs

        url = "https://fdroid.example.org/repo"
        bad_manifests = (
            {"version": 1, "repo_url": url, "sha256": "xyz", "fingerprints": ["b" * 64]},
            {"version": 1, "repo_url": url, "sha256": "a" * 64, "fingerprints": [123]},
            {"version": 1, "repo_url": url, "sha256": "a" * 64, "fingerprints": ["b" * 63]},
        )
        for manifest in bad_manifests:
            with self.subTest(manifest=manifest):
                with patch.object(_vs, "_HAS_JSONSCHEMA", False):
                    with self.assertRaises(SchemaError):
                        validate_manifest_schema(json.dumps(manifest))

        valid = {"version": 1, "repo_url": url, "sha256": "a" * 64, "fingerprints": ["b" * 64]}
        with patch.object(_vs, "_HAS_JSONSCHEMA", False):
            self.assertEqual(validate_manifest_schema(json.dumps(valid))["version"], 1)

    def test_plugin_discovery_and_cli_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            plugin_dir = tmp_path / "output_plugins"
            plugin_dir.mkdir()
            (plugin_dir / "custom_exporter.py").write_text(
                "from cerebroflow_golden.plugins import BasePlugin\n"
                "class Plugin(BasePlugin):\n"
                "    name = 'custom_exporter'\n"
                "    def render(self, report):\n"
                "        return report['repo_url']\n",
                encoding="utf-8",
            )
            loaded = discover_plugins(extra_plugin_dir=plugin_dir)
            self.assertEqual([p.name for p in loaded], ["manifest_audit", "custom_exporter"])
            rendered = ManifestAuditPlugin().render(
                {"repo_url": "https://fdroid.example.org/repo", "version": 1, "sha256": "a" * 64}
            )
            self.assertIn("https://fdroid.example.org/repo", rendered)

            der_bytes = _sample_der_bytes(0x11)
            fp = extract_der_cert_fingerprints(der_bytes)[0]
            manifest_file = tmp_path / "manifest.json"
            manifest_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "a" * 64,
                        "fingerprints": [fp],
                    }
                ),
                encoding="utf-8",
            )
            out_dir = tmp_path / "out_artifacts"
            out_buf = io.StringIO()
            with patch("sys.stdout", out_buf):
                rc = run_cli(
                    [
                        "--manifest",
                        str(manifest_file),
                        "--der-hex",
                        der_bytes.hex(),
                        "--plugins-dir",
                        str(plugin_dir),
                        "--emit-report",
                        "--output-dir",
                        str(out_dir),
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(out_buf.getvalue())
            self.assertEqual(payload["matched_fingerprint"], fp)
            self.assertEqual(payload["status"], "verified")

            audit_file = out_dir / "manifest_audit.txt"
            custom_file = out_dir / "custom_exporter.txt"
            self.assertTrue(audit_file.is_file())
            self.assertTrue(custom_file.is_file())
            self.assertIn("https://fdroid.example.org/repo", audit_file.read_text(encoding="utf-8"))
            self.assertEqual(custom_file.read_text(encoding="utf-8"), "https://fdroid.example.org/repo\n")
            self.assertEqual(stat.S_IMODE(audit_file.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(custom_file.stat().st_mode), 0o600)

    def test_cli_fails_closed_on_invalid_flags_and_mismatched_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            manifest_file = tmp_path / "manifest.json"
            manifest_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "a" * 64,
                        "fingerprints": ["b" * 64],
                    }
                ),
                encoding="utf-8",
            )
            out_dir = tmp_path / "out_dir"

            for bad_args in (
                ["--manifest", str(manifest_file), "--emit-report"],
                ["--manifest", str(manifest_file), "--output-dir", str(out_dir)],
                ["--manifest", str(manifest_file), "--der-hex", "not-hex"],
                ["--manifest", str(manifest_file), "--der-hex", "3082010a0282010100"],
                ["--manifest", str(manifest_file), "--der-hex", "3082010a0282010100998877"],
            ):
                err_buf = io.StringIO()
                with patch("sys.stderr", err_buf):
                    rc = run_cli(bad_args)
                self.assertEqual(rc, 1)
                self.assertTrue(err_buf.getvalue().startswith("Error: "))

    def test_cli_der_file_and_emit_report_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            der_bytes = _sample_der_bytes(0x44)
            der_path = tmp_path / "repo_cert.der"
            der_path.write_bytes(der_bytes)
            fp = extract_der_cert_fingerprints(der_bytes)[0]

            manifest_file = tmp_path / "manifest.json"
            manifest_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "c" * 64,
                        "fingerprints": [fp],
                    }
                ),
                encoding="utf-8",
            )
            out_dir = tmp_path / "emitted"
            out_buf = io.StringIO()
            with patch("sys.stdout", out_buf):
                rc = run_cli(
                    [
                        "--manifest",
                        str(manifest_file),
                        "--der-file",
                        str(der_path),
                        "--emit-report",
                        "--output-dir",
                        str(out_dir),
                    ]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(out_buf.getvalue())
            self.assertEqual(payload["matched_fingerprint"], fp)
            self.assertIn("emitted_artifacts", payload)
            emitted_file = out_dir / "manifest_audit.txt"
            self.assertTrue(emitted_file.is_file())
            self.assertEqual(stat.S_IMODE(emitted_file.stat().st_mode), 0o600)

    def test_cli_fails_closed_on_missing_manifest_or_der_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            missing_manifest = tmp_path / "missing_manifest.json"
            err_buf = io.StringIO()
            with patch("sys.stderr", err_buf):
                rc_manifest = run_cli(["--manifest", str(missing_manifest)])
            self.assertEqual(rc_manifest, 1)
            self.assertTrue(err_buf.getvalue().startswith("Error: "))

            valid_manifest = tmp_path / "manifest.json"
            valid_manifest.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "d" * 64,
                        "fingerprints": ["e" * 64],
                    }
                ),
                encoding="utf-8",
            )
            missing_der = tmp_path / "missing.der"
            err_buf_der = io.StringIO()
            with patch("sys.stderr", err_buf_der):
                rc_der = run_cli(["--manifest", str(valid_manifest), "--der-file", str(missing_der)])
            self.assertEqual(rc_der, 1)
            self.assertTrue(err_buf_der.getvalue().startswith("Error: "))

    def test_discover_plugins_error_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            self.assertEqual(
                [p.name for p in discover_plugins(extra_plugin_dir=tmp_path / "nonexistent")],
                ["manifest_audit"],
            )

            not_a_dir = tmp_path / "file.txt"
            not_a_dir.write_text("x", encoding="utf-8")
            with self.assertRaises(ConfigError):
                discover_plugins(extra_plugin_dir=not_a_dir)

            broken_dir = tmp_path / "broken_plugins"
            broken_dir.mkdir()
            (broken_dir / "bad_plugin.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
            with self.assertRaises(DeploymentError):
                discover_plugins(extra_plugin_dir=broken_dir)


    def test_plugin_non_subclass_and_cli_output_file_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            non_plugin_dir = tmp_path / "non_plugin_dir"
            non_plugin_dir.mkdir()
            (non_plugin_dir / "helper_only.py").write_text(
                "VALUE = 123\n",
                encoding="utf-8",
            )
            plugins = discover_plugins(extra_plugin_dir=non_plugin_dir)
            self.assertEqual([p.name for p in plugins], ["manifest_audit"])

            der_bytes = _sample_der_bytes(0x77)
            fp = extract_der_cert_fingerprints(der_bytes)[0]
            manifest_file = tmp_path / "manifest.json"
            manifest_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "a" * 64,
                        "fingerprints": [fp],
                    }
                ),
                encoding="utf-8",
            )
            file_as_out_dir = tmp_path / "not_a_directory"
            file_as_out_dir.write_text("occupied", encoding="utf-8")

            with self.assertRaises(FileExistsError):
                run_cli(
                    [
                        "--manifest",
                        str(manifest_file),
                        "--der-hex",
                        der_bytes.hex(),
                        "--emit-report",
                        "--output-dir",
                        str(file_as_out_dir),
                    ]
                )

    def test_digest_case_and_304_metadata_update_and_plugin_render_error(self) -> None:
        payload = b"golden-payload"
        digest_hex = hashlib.sha256(payload).hexdigest()
        self.assertEqual(verify_sha256_digest(payload, digest_hex.upper()), digest_hex)
        with self.assertRaises(VerificationError):
            verify_sha256_digest(payload, "g" * 64)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cache_file = tmp_path / "cache.json"
            store = LocalCacheStore(cache_file)
            store.save_all({})
            self.assertEqual(store.load_all(), {})
            self.assertEqual(stat.S_IMODE(cache_file.stat().st_mode), 0o600)

            url = "https://fdroid.example.org/repo/index-v1.json"
            first = evaluate_repositories_concurrently(
                [url],
                lambda _u, _p: (200, '{"v":1}', '"etag-initial"', "Sun, 29 Nov 2026 09:00:00 GMT"),
                store,
            )
            self.assertEqual(len(first[url]), 64)

            evaluate_repositories_concurrently(
                [url],
                lambda _u, _p: (304, "", '"etag-rotated"', "Sun, 29 Nov 2026 09:30:00 GMT"),
                store,
            )
            updated = store.load_all()[url]
            self.assertEqual(updated.etag, '"etag-rotated"')
            self.assertEqual(updated.last_modified, "Sun, 29 Nov 2026 09:30:00 GMT")

            plugin_dir = tmp_path / "failing_render_plugins"
            plugin_dir.mkdir()
            (plugin_dir / "boom_renderer.py").write_text(
                "from cerebroflow_golden.plugins import BasePlugin\n"
                "class Plugin(BasePlugin):\n"
                "    name = 'boom_renderer'\n"
                "    def render(self, report):\n"
                "        raise RuntimeError('render boom')\n",
                encoding="utf-8",
            )
            der_bytes = _sample_der_bytes(0xaa)
            fp = extract_der_cert_fingerprints(der_bytes)[0]
            manifest_file = tmp_path / "manifest.json"
            manifest_file.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "a" * 64,
                        "fingerprints": [fp],
                    }
                ),
                encoding="utf-8",
            )
            out_dir = tmp_path / "nested" / "out"
            err_buf = io.StringIO()
            with patch("sys.stderr", err_buf):
                rc = run_cli(
                    [
                        "--manifest",
                        str(manifest_file),
                        "--der-hex",
                        der_bytes.hex(),
                        "--plugins-dir",
                        str(plugin_dir),
                        "--emit-report",
                        "--output-dir",
                        str(out_dir),
                    ]
                )
            self.assertEqual(rc, 1)
            self.assertTrue(err_buf.getvalue().startswith("Error: "))

    def test_schema_bool_version_der_malformed_and_audit_defaults(self) -> None:
        with self.assertRaises(SchemaError):
            validate_manifest_schema(
                json.dumps(
                    {
                        "version": True,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "a" * 64,
                        "fingerprints": ["b" * 64],
                    }
                )
            )
        with self.assertRaises(SchemaError):
            validate_manifest_schema(
                json.dumps(
                    {
                        "version": 1,
                        "repo_url": "https://fdroid.example.org/repo",
                        "sha256": "a" * 64,
                        "fingerprints": [123],
                    }
                )
            )

        from cerebroflow_golden import verification_and_schema as _vs

        if _vs._HAS_CRYPTOGRAPHY:
            with self.assertRaises(VerificationError):
                extract_der_cert_fingerprints(b"\xff\x00\x01")
        else:
            raw_fps = extract_der_cert_fingerprints(b"\xff\x00\x01")
            self.assertGreaterEqual(len(raw_fps), 1)

        formatter = StructuredAuditFormatter()
        plain_record = logging.LogRecord(
            name="cerebroflow.golden",
            level=logging.WARNING,
            pathname=__file__,
            lineno=10,
            msg="cache_revalidated",
            args=(),
            exc_info=None,
        )
        parsed = json.loads(formatter.format(plain_record))
        self.assertEqual(parsed["event"], "cache_revalidated")

if __name__ == "__main__":
    unittest.main()
