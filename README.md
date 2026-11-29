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
