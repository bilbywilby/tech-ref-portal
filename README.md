Tech Reference Portal (tech-ref-portal)
1. Project Overview
tech-ref-portal is a monorepo combining TypeScript workspace packages and a React workbench (packages/*, apps/portal-web) with Python resilience primitives (core/lib/ultra/wildcards), graph validation (scripts/validate_portal_graph.py), pre-commit enforcement (.githooks/pre-commit), and Oblivion episode/HTTP handling (app/oblivion.py). It is designed for systems and platform engineers developing in Termux, Linux, or CI environments who need deterministic dependency graph checks, atomic local state/locking, and reproducible verification suites.
tech-ref-portal enforces acyclic, layer-segregated monorepo dependencies alongside zero-dependency Python resilience primitives—SQLite BEGIN IMMEDIATE leases with monotonic fencing tokens, dynamic cooldown circuit breakers, flock-backed file locks with .meta sidecar cleanup, SHA-256/fingerprint checkpoints, and HTTP boundary hardening (X-Oblivion-Token, MAX_BODY_BYTES, optimistic CAS expect_version, and req_key idempotency)—all runnable via non-interactive shell workflows and unittest.
2. Project Status
 * Maturity Level: Active engineering / hardening stage (core graph checks, wildcards primitives, Oblivion HTTP endpoints, and .githooks/pre-commit hook tests are implemented and passing unittest).
 * Maintenance Status: Actively maintained on main (github.com:bilbywilby/tech-ref-portal).
 * Known Constraints:
   * LeaseManager and IdempotencyLedger use SQLite transactions; instantiate per-thread instances rather than sharing a single sqlite3.Connection across threads.
   * .githooks/pre-commit enforces graph rules on commits when core.hooksPath is set to .githooks, but commits using HUSKY=0 or --no-verify bypass client-side hooks and still require CI/script validation.
| Platform / Runtime | Support Status | Notes |
|---|---|---|
| Termux (aarch64, Android) | Primary dev target | Tested with Python 3 (unittest -X faulthandler), bash heredocs (set -euo pipefail, umask 077), and git |
| Linux / Debian / CI (x86_64 / aarch64) | Supported | Runs python3 scripts/validate_portal_graph.py, unittest, and TypeScript tsc --noEmit |
| macOS / BSD | Partial | POSIX fcntl.flock and git hooks work; verify shell flags and python3 path |
3. Features & Capabilities
Core Features
 * Monorepo Registry & Layer Graph Validation (packages/portal-registry/src/index.ts, scripts/validate_portal_graph.py): Tracks workspace nodes (@portal/compliance-core, @portal/resilience-sync, @portal/portal-registry, @portal/portal-web), verifies workspace directory paths, rejects dependency cycles, and enforces layer rules (package cannot depend on app; app cannot depend on app).
 * Pre-Commit Graph Sentry (.githooks/pre-commit): Runs python3 scripts/validate_portal_graph.py from the repository root (git rev-parse --show-toplevel) prior to commit.
 * Wildcards Resilience Primitives (core/lib/ultra/wildcards):
   * Leases (lease.py): SQLite BEGIN IMMEDIATE transactions with TTL expiration and strictly monotonic fencing tokens tracked across release() and expired takeovers.
   * Idempotency (idempotency.py): Deduplicates claimed/completed keys and exposes stored results via AlreadyDone.
   * Circuit Breaker (circuit.py): Transitions CLOSED -> OPEN -> HALF_OPEN dynamically as cooldown elapses and re-opens on failed probes.
   * File Lock (filelock.py): Uses fcntl.flock with non-blocking polling, LockBusy, and atomic <lock>.meta sidecar writes and cleanup on exit.
   * Checkpointer (checkpoint.py): Canonicalizes inputs into a fingerprint, writes <name>.ckpt.json atomically (0o600), verifies SHA-256 digests and input fingerprints on load(), and supports invalidate().
   * Audit Chain (auditchain.py): Appends hash-chained entries and detects edits or deletions.
 * Oblivion Engine & HTTP Handler (app/oblivion.py): Manages episodes, aliases, and statutory email templates with chain verification, slug/outcome validation, X-Oblivion-Token authentication, MAX_BODY_BYTES enforcement (413), optimistic CAS (expect_version -> 409), and req_key idempotency.
 * Interactive Workbench (apps/portal-web/src/workbench.tsx, apps/portal-web/src/index.ts): Provides a guided 4-stage walkthrough, graph inspector, resilience/fingerprint and token/body-limit checks, Termux heredoc reference, and a field guide.
Advanced Capabilities
 * Isolated Sabotage & Hook Verification: Tests simulate corrupted .meta sidecars, concurrent expired lease takeovers, oversized/malformed HTTP payloads, and cyclic or invalid-layer graphs inside temporary git repositories.
 * Layer-Segregated TypeScript Packages: Separates compliance schemas/validators (@portal/compliance-core), vector clock helpers (@portal/resilience-sync), registry metadata (@portal/portal-registry), and web UI (@portal/portal-web).
4. Installation Guide
Prerequisites
 * Git (with hook support via core.hooksPath)
 * Python 3.11+ (standard library is sufficient for scripts/validate_portal_graph.py and unittest; install pytest / pydantic if running optional schema suites)
 * Node.js & TypeScript (tsc) (for typechecking packages/* and apps/portal-web)
Installation Methods
 * Clone and Configure Git Hooks:
git clone https://github.com/bilbywilby/tech-ref-portal.git
cd tech-ref-portal
git config core.hooksPath .githooks
chmod 0755 .githooks/pre-commit

 * Verify Graph and Unit Tests:
python3 scripts/validate_portal_graph.py
PYTHONPATH=".:core/lib/ultra:scripts" python3 -X faulthandler -m unittest discover -s tests -v

5. Usage & Configuration
Quick Start
Run the graph validator and unit test suite from the repository root:
cd "$HOME/tech-ref-portal"
python3 scripts/validate_portal_graph.py
PYTHONPATH=".:core/lib/ultra:scripts" python3 -X faulthandler -m unittest discover -s tests -v

Configuration & Environment Variables
| Variable / Setting | Purpose | Default / Expected Value |
|---|---|---|
| core.hooksPath | Points Git to repository-managed hooks | .githooks |
| PYTHONPATH | Module search path for unittest runs | .:core/lib/ultra:scripts |
| X-Oblivion-Token | HTTP header required by make_handler | Matching token string passed to make_handler(engine, token) |
| MAX_BODY_BYTES | Maximum accepted HTTP request body size before returning 413 | 1048576 (1 MiB) |
| HUSKY | Set to 0 only when intentionally bypassing commit hooks during staged edits | Unset (hooks active) |
CLI & API Usage
 * Validate Monorepo Graph:
python3 scripts/validate_portal_graph.py

Outputs a JSON status object ({"ok": true, "nodeCount": 4, "errors": []}) and exits 0 when valid or non-zero when paths, layer rules, or DAG constraints fail.
 * Oblivion HTTP Endpoints (make_handler):
   * GET /episodes — Lists episodes (requires X-Oblivion-Token).
   * POST /episodes/start — Starts an episode (service, jurisdiction, optional req_key).
   * POST /episodes/outcome — Advances an episode (episode_id, status, expect_version, optional req_key); returns 409 on stale expect_version.
   * POST /aliases — Registers a service alias (alias, canonical).
   * POST /emails/enhance — Generates outreach text for a service and jurisdiction.
6. Testing & Validation
The repository uses unittest across tests/ (test_oblivion.py, test_oblivion_hardening.py, test_portal_graph.py, test_reconcile_and_push.py, test_wildcards_checkpoint_circuit.py, test_wildcards_sabotage.py, test_wildcards_wave2.py, and test_wildcards_wave3.py).
Run the full test suite and graph check:
python3 scripts/validate_portal_graph.py
PYTHONPATH=".:core/lib/ultra:scripts" python3 -X faulthandler -m unittest discover -s tests -v

For TypeScript packages and apps/portal-web, run tsc --noEmit in each package/app directory containing a tsconfig.json.
7. Contributing Guidelines
 * Keep changes scoped and enforce strict shell defaults (set -euo pipefail, umask 077) in automation scripts.
 * Respect monorepo layer boundaries: packages/* may depend on other packages/* nodes, and apps/* may depend on packages/* nodes, with no cycles or app -> app edges.
 * Run python3 scripts/validate_portal_graph.py and the unittest suite before committing.
 * Keep .githooks/pre-commit enabled (git config core.hooksPath .githooks) so graph checks run on commits.
8. Performance & Benchmarks
 * The full unittest suite (~41 tests, including temporary SQLite databases, ThreadingHTTPServer HTTP calls, and temporary git hook subprocesses) completes in roughly 2–3 seconds on mobile/Termux hardware.
 * Checkpointer writes atomic files via temp file + os.replace (0o600) and validates SHA-256 digests on load; file_lock uses non-blocking fcntl.flock(..., LOCK_NB) polling rather than holding blocking kernel locks indefinitely during contention checks.
9. Security Considerations
 * Authentication: make_handler checks X-Oblivion-Token using constant-time comparison (hmac.compare_digest) and rejects missing or mismatched tokens.
 * Payload & State Boundaries: make_handler enforces MAX_BODY_BYTES (413), rejects invalid JSON or schema/slug/outcome inputs (400/422), and protects state transitions with expect_version (409).
 * File Permissions & Atomicity: State/lock artifacts use private modes (0o600 files / 0o700 directories under umask 077) and atomic replacement (os.replace) to avoid torn reads or partial writes.
 * Reporting Issues: Open an issue or security report on github.com:bilbywilby/tech-ref-portal with reproduction steps and relevant test output (avoiding real PII or production secrets).
10. Dependency Management
 * Python Core & Tests: Relies on the Python standard library (sqlite3, hmac, hashlib, fcntl, http.server, http.client, unittest, pathlib, json, tempfile) with no required third-party runtime packages for the core modules tested in tests/.
 * TypeScript / React (packages/*, apps/portal-web): Uses TypeScript (tsc --noEmit) and React / lucide-react in apps/portal-web/src/workbench.tsx; keep package manifests and tsconfig.json aligned with workspace paths.
11. Changelog
 * Pre-Commit Hook & Graph Tests: Added .githooks/pre-commit, configured core.hooksPath, and added tests in tests/test_portal_graph.py verifying rejection of cyclic graphs, package -> app dependencies, and app -> app dependencies.
 * Portal Workbench: Added PortalWorkbench in apps/portal-web/src/workbench.tsx and exported it from apps/portal-web/src/index.ts.
 * Oblivion & Wildcards Hardening: Added tests for req_key idempotent replay, 401/400/404/409/413 HTTP responses, monotonic lease takeover tokens, .meta sidecar cleanup, dynamic HALF_OPEN circuit state, and canonical checkpoint fingerprinting.
12. Additional Resources
 * Repository: [https://github.com/bilbywilby/tech-ref-portal](https://github.com/bilbywilby/tech-ref-portal)
 * Key Modules:
   * scripts/validate_portal_graph.py
   * .githooks/pre-commit
   * core/lib/ultra/wildcards/
   * app/oblivion.py
   * packages/portal-registry/src/index.ts
   * apps/portal-web/src/workbench.tsx
13. Licensing
Check the repository's LICENSE file for exact license terms. If no LICENSE file is present in a checkout, contact the repository maintainer (bilbywilby) before redistributing or using the code commercially.
14. Metadata
 * Project: tech-ref-portal (github.com:bilbywilby/tech-ref-portal)
 * Maintainer: bilbywilby
 * Last Updated: 2026-11-29


# tech-ref-portal

Technical reference monorepo for `bilbywilby/tech-ref-portal` (public), covering golden repository verification, zero-trust Android architecture primitives, POSIX automation scripts, and reference project modules.

## Portal Index

| Module / Path | Role | Verification & Runtime Notes |
| :--- | :--- | :--- |
| `packages/cerebroflow-golden-repo/` | Golden repository schema, certificate fingerprint, retry, cache, and CLI verification | Python standard-library `unittest` suite with JSONL audit output |
| `packages/enterprise-secure-mobile-skeleton/` | Android zero-trust skeleton (`SqlCipherDatabaseConfig`, `AndroidKeystoreManager`, hash-chained `AuditLogger`, `SpkiCertificatePinnerConfig`) | Managed via `mobile_ctl.sh` and `MANIFEST.sha256` (`0600`); supports `RUN_GRADLE=0` in Termux |
| `scripts/monorepo_full_verify_and_ship.sh` | Monorepo verification, manifest refresh, commit, and push pipeline | Enforces `umask 077` and `0700` script permissions; commits with `HUSKY=0` when `eslint` is absent |
| `scripts/reconcile_and_push.sh` | Workspace archive unpacking, audit staging, security exclusions, and target repo push | Controlled via `TARGET_REPO`, `STAGE_DIR`, and `LOG_DIR`; mode `0700` |
| `Active_Projects/` | Reference and legacy project modules (including Maven `demo` submodules) | Reference/archived modules; verify JVM/Maven dependencies separately from core portal checks |

## Environment Strategy

* **Termux (`aarch64`):** Run `RUN_GRADLE=0` for manifest-only mobile skeleton checks and targeted `unittest` runs locally. Keep `umask 077`, `0700` on scripts, and `0600` on `MANIFEST.sha256`.
* **Linux / CI (`x86_64`):** Run full JVM/Gradle checks, lockfile/dependency validation, and end-to-end verification in `.github/workflows/ci.yml`.

## Shipping Workflow

Stage intended changes and run `scripts/monorepo_full_verify_and_ship.sh` so tests, `MANIFEST.sha256` integrity checks, and `mobile_ctl.sh` checks execute before committing and pushing to `main`.
