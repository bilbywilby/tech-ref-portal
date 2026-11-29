# Security Policy

## Reporting a Vulnerability

Do not disclose exploit details, credentials, private keys, or sensitive internal records in public issues. Report suspected vulnerabilities privately through GitHub security advisories or private contact with `bilbywilby`.

Include:

* Affected paths, packages, or commit/tag identifiers.
* Reproduction steps and environment context (such as Termux `aarch64` or Linux `x86_64`).
* Impact summary and any proposed fix.

## Repository Security Hygiene

* **Permissions & Integrity:** Automation scripts use `umask 077` and `0700` permissions, while `packages/enterprise-secure-mobile-skeleton/MANIFEST.sha256` uses `0600` permissions and SHA-256 verification.
* **Secret & Artifact Hygiene:** Do not commit `.env` files, keys, tokens, credentials, or staging/log directories to public branches.
* **Dependency Hygiene:** Track Dependabot alerts on `https://github.com/bilbywilby/tech-ref-portal/security/dependabot` and keep manifests and lockfiles updated.
