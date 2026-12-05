#!/usr/bin/env python3
"""Verify (and optionally align) tech-ref-portal to the pinned commit.

Read-only by default. Pass --apply to fetch origin/main and hard-reset to the
pinned commit, which is refused unless the working tree is clean.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

PINNED_COMMIT = "0a2fc2a7f311295dc48b9356fef18bb37d5773a6"
REPO_SLUG = "bilbywilby/tech-ref-portal"
WB_FILE = Path("apps/portal-web/src/workbench.tsx")
UI_GRADLE = Path("packages/enterprise-secure-mobile-skeleton/core/ui/build.gradle.kts")
JUNIT_DEP = 'testImplementation("junit:junit:4.13.2")'
TS_SIGNATURES: tuple[str, ...] = (
    "interface GraphNodeLike",
    "function validateGraphModel(nodes: GraphNodeLike[])",
    "function canonicalizeValue(val: unknown): unknown",
    "function computeCanonicalFingerprint(obj: unknown): string",
    "function constantTimeTokenMatch(provided: unknown, expected: unknown): boolean",
)


def run(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return run(["git", *args], repo)


def check_head(repo: Path) -> list[str]:
    proc = git(repo, "rev-parse", "HEAD")
    if proc.returncode != 0:
        return [f"cannot read HEAD: {proc.stderr.strip()}"]
    head = proc.stdout.strip()
    if head != PINNED_COMMIT:
        return [f"HEAD is {head[:7]}, expected {PINNED_COMMIT[:7]}"]
    return []


def apply_alignment(repo: Path) -> list[str]:
    if git(repo, "status", "--porcelain").stdout.strip():
        return ["working tree dirty; commit or stash before --apply"]
    failures: list[str] = []
    fetch = git(repo, "fetch", "-q", "origin", "main")
    if fetch.returncode != 0:
        failures.append(f"fetch failed: {fetch.stderr.strip()}")
    reset = git(repo, "reset", "--hard", PINNED_COMMIT)
    if reset.returncode != 0:
        failures.append(f"reset failed: {reset.stderr.strip()}")
    return failures


def check_ts_signatures(repo: Path) -> list[str]:
    path = repo / WB_FILE
    if not path.is_file():
        return [f"missing file: {WB_FILE}"]
    src = path.read_text(encoding="utf-8")
    return [f"TS signature missing: {sig}" for sig in TS_SIGNATURES if sig not in src]


def check_junit_pin(repo: Path) -> list[str]:
    path = repo / UI_GRADLE
    if not path.is_file():
        return [f"missing file: {UI_GRADLE}"]
    if JUNIT_DEP not in path.read_text(encoding="utf-8"):
        return [f"JUnit pin absent (not auto-patched): {JUNIT_DEP}"]
    return []


def check_ci(repo: Path) -> list[str]:
    cmd = [
        "gh", "run", "list", "-R", REPO_SLUG, "--commit", PINNED_COMMIT,
        "--limit", "30", "--json", "conclusion,workflowName",
    ]
    try:
        proc = run(cmd, repo)
    except FileNotFoundError:
        return ["gh CLI not installed (pkg install gh)"]
    if proc.returncode != 0:
        return [f"gh failed (upgrade gh if --commit is rejected): {proc.stderr.strip()}"]
    runs = json.loads(proc.stdout or "[]")
    if not runs:
        return ["no workflow runs found for pinned commit"]
    # gh lists newest first; judge each workflow by its latest run only.
    latest: dict[str, str | None] = {}
    for item in runs:
        latest.setdefault(str(item.get("workflowName")), item.get("conclusion"))
    return [
        f"workflow not successful: {name} ({conclusion or 'pending'})"
        for name, conclusion in latest.items()
        if conclusion != "success"
    ]


def report(label: str, failures: list[str]) -> bool:
    if failures:
        for msg in failures:
            print(f"FAIL [{label}]: {msg}")
        return False
    print(f"ok   [{label}]")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.home() / "tech-ref-portal")
    parser.add_argument("--apply", action="store_true", help="fetch and hard-reset to pinned commit")
    parser.add_argument("--skip-ci", action="store_true", help="skip the gh workflow check")
    args = parser.parse_args(argv)

    repo: Path = args.repo.resolve()
    if not (repo / ".git").exists():
        print(f"FAIL: not a git repository: {repo}")
        return 1

    ok = True
    if args.apply:
        ok &= report("apply", apply_alignment(repo))
        if not ok:
            return 1
    ok &= report("head", check_head(repo))
    ok &= report("ts-signatures", check_ts_signatures(repo))
    ok &= report("junit-pin", check_junit_pin(repo))
    if not args.skip_ci:
        ok &= report("ci", check_ci(repo))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
