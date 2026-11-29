from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from .errors import PipelineError, VerificationError
from .plugins import discover_plugins
from .verification_and_schema import (
    normalize_sha256_hex,
    validate_manifest_schema,
    verify_certificate_fingerprints,
)


def run_cli(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="cerebroflow-golden",
        description="Validate Golden Repository manifest schema and certificate fingerprints.",
    )
    parser.add_argument("--manifest", required=True, help="Path to manifest JSON file")
    parser.add_argument("--der-file", help="Path to DER-encoded certificate or PKCS7 file")
    parser.add_argument("--der-hex", help="Hex-encoded DER certificate or PKCS7 bytes")
    parser.add_argument("--plugins-dir", help="Optional directory containing output_plugins/*.py")

    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        manifest_path = Path(args.manifest)
        if not manifest_path.is_file():
            raise PipelineError(f"Manifest file not found: {manifest_path}")

        manifest = validate_manifest_schema(manifest_path.read_text(encoding="utf-8"))
        matched_fp: str | None = None

        der_bytes: bytes | None = None
        if args.der_file:
            der_path = Path(args.der_file)
            if not der_path.is_file():
                raise VerificationError(f"DER file not found: {der_path}")
            der_bytes = der_path.read_bytes()
        elif args.der_hex:
            cleaned_hex = "".join(args.der_hex.split())
            try:
                der_bytes = bytes.fromhex(cleaned_hex)
            except ValueError as exc:
                raise VerificationError(f"Invalid --der-hex value: {exc}") from exc

        if der_bytes is not None:
            allowed = [normalize_sha256_hex(fp) for fp in manifest["fingerprints"]]
            matched_fp = verify_certificate_fingerprints(der_bytes, allowed)

        plugins_dir = Path(args.plugins_dir) if args.plugins_dir else None
        plugins = discover_plugins(extra_plugin_dir=plugins_dir)

        report = {
            "status": "verified",
            "version": manifest["version"],
            "repo_url": manifest["repo_url"],
            "sha256": normalize_sha256_hex(str(manifest["sha256"])),
            "matched_fingerprint": matched_fp,
            "plugins_loaded": [p.name for p in plugins],
        }
        sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
        return 0
    except PipelineError as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


def main() -> None:
    raise SystemExit(run_cli())


if __name__ == "__main__":
    main()
