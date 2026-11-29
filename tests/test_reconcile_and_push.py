from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile
import unittest


class ReconcileAndPushDryRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.monorepo_root = pathlib.Path(__file__).resolve().parent.parent
        cls.script_path = cls.monorepo_root / "scripts" / "reconcile_and_push.sh"
        if not cls.script_path.is_file():
            raise unittest.SkipTest(f"Script missing: {cls.script_path}")

    def _write_git_stub(self, bin_dir: pathlib.Path, push_log: pathlib.Path) -> pathlib.Path:
        bin_dir.mkdir(parents=True, exist_ok=True)
        real_git = os.environ.get("REAL_GIT_BIN") or "/data/data/com.termux/files/usr/bin/git"
        if not os.path.isfile(real_git):
            real_git = "/usr/bin/git"
        stub = bin_dir / "git"
        stub.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            'case "${1:-}" in\n'
            "  push)\n"
            '    printf \'%s\\n\' "$*" >> "$STUB_GIT_PUSH_LOG"\n'
            "    exit 0\n"
            "    ;;\n"
            "  *)\n"
            f'    exec "{real_git}" "$@"\n'
            "    ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        os.chmod(stub, 0o700)
        return stub

    def test_reconcile_stages_and_intercepts_push_in_isolated_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory(prefix="reconcile-dry-run-") as tmp:
            tmp_path = pathlib.Path(tmp)
            fake_home = tmp_path / "home"
            stage_dir = tmp_path / "goldenfoss-staging"
            log_dir = tmp_path / "audit-logs"
            stub_bin = tmp_path / "stub-bin"
            push_log = tmp_path / "git-push.log"
            target_repo = "https://example.invalid/stub/Goldenfoss.git"

            fake_home.mkdir(parents=True, exist_ok=True)
            stage_dir.mkdir(parents=True, exist_ok=True)
            log_dir.mkdir(parents=True, exist_ok=True)
            (stage_dir / "sample.txt").write_text("hello stub\n", encoding="utf-8")

            self._write_git_stub(stub_bin, push_log)

            run_env = os.environ.copy()
            run_env.update(
                {
                    "HOME": str(fake_home),
                    "PATH": f"{stub_bin}:{run_env.get('PATH', '/data/data/com.termux/files/usr/bin:/usr/bin:/bin')}",
                    "STUB_GIT_PUSH_LOG": str(push_log),
                    "TARGET_REPO": target_repo,
                    "STAGE_DIR": str(stage_dir),
                    "LOG_DIR": str(log_dir),
                    "GIT_AUTHOR_NAME": "Test Runner",
                    "GIT_AUTHOR_EMAIL": "runner@example.invalid",
                    "GIT_COMMITTER_NAME": "Test Runner",
                    "GIT_COMMITTER_EMAIL": "runner@example.invalid",
                    "HUSKY": "0",
                }
            )

            proc = subprocess.run(
                ["bash", str(self.script_path)],
                cwd=tmp_path,
                env=run_env,
                input="",
                text=True,
                capture_output=True,
                timeout=30,
            )
            self.assertEqual(
                proc.returncode,
                0,
                msg=(
                    f"reconcile_and_push.sh failed (rc={proc.returncode}):\n"
                    f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
                ),
            )
            self.assertTrue(
                push_log.is_file(),
                msg=f"Expected stubbed git push log at {push_log}; stdout:\n{proc.stdout}",
            )
            pushed_invocations = push_log.read_text(encoding="utf-8").strip().splitlines()
            self.assertGreaterEqual(len(pushed_invocations), 1)
            self.assertTrue(pushed_invocations[-1].startswith("push"))


if __name__ == "__main__":
    unittest.main()
