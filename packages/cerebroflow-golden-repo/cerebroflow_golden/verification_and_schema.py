from __future__ import annotations

import hashlib
import json
from typing import Any

from .errors import SchemaError, VerificationError

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.hazmat.primitives.serialization import pkcs7

    _HAS_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover
    _HAS_CRYPTOGRAPHY = False

try:
    from jsonschema import Draft202012Validator

    _HAS_JSONSCHEMA = True
except ImportError:  # pragma: no cover
    _HAS_JSONSCHEMA = False


GOLDEN_MANIFEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["version", "repo_url", "sha256", "fingerprints"],
    "additionalProperties": True,
    "properties": {
        "version": {"type": "integer", "minimum": 1},
        "repo_url": {"type": "string", "minLength": 1},
        "sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
        "fingerprints": {
            "type": "array",
            "minItems": 1,
            "items": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
        },
    },
}


def normalize_sha256_hex(digest_hex: str) -> str:
    cleaned = digest_hex.strip().lower().removeprefix("sha256:")
    if len(cleaned) != 64 or any(ch not in "0123456789abcdef" for ch in cleaned):
        raise VerificationError(f"Invalid SHA-256 hex digest: {digest_hex!r}")
    return cleaned


def extract_der_cert_fingerprints(der_payload: bytes) -> list[str]:
    """Extracts lowercase SHA-256 fingerprints from DER X.509 or PKCS7 bytes."""
    if not der_payload:
        raise VerificationError("Empty DER certificate or PKCS7 envelope")

    if _HAS_CRYPTOGRAPHY:
        try:
            certs = pkcs7.load_der_pkcs7_certificates(der_payload)
            if certs:
                return [
                    cert.fingerprint(hashes.SHA256()).hex().lower()
                    for cert in certs
                ]
        except Exception:  # noqa: BLE001
            pass

        try:
            cert = x509.load_der_x509_certificate(der_payload)
            return [cert.fingerprint(hashes.SHA256()).hex().lower()]
        except Exception as exc:  # noqa: BLE001
            raise VerificationError("Failed to parse DER X.509 or PKCS7 payload") from exc

    # Fallback when cryptography is not installed in the local Python environment.
    return [hashlib.sha256(der_payload).hexdigest().lower()]


def verify_certificate_fingerprints(
    der_payload: bytes,
    allowed_fingerprints: set[str] | list[str] | tuple[str, ...],
) -> str:
    """Verifies at least one certificate fingerprint matches allowed SHA-256 digests."""
    allowed = {normalize_sha256_hex(fp) for fp in allowed_fingerprints}
    if not allowed:
        raise VerificationError("No allowed signing fingerprints configured")

    actual_fps = extract_der_cert_fingerprints(der_payload)
    for actual in actual_fps:
        if actual in allowed:
            return actual

    raise VerificationError(
        f"Signing certificate fingerprint mismatch: actual={actual_fps}, allowed={sorted(allowed)}"
    )


def validate_manifest_schema(manifest_json_text: str) -> dict[str, Any]:
    """Parses and validates a Golden Repository manifest JSON document."""
    try:
        data = json.loads(manifest_json_text)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Manifest JSON parse failure: {exc}") from exc

    if not isinstance(data, dict):
        raise SchemaError("Manifest root must be a JSON object")

    if _HAS_JSONSCHEMA:
        validator = Draft202012Validator(GOLDEN_MANIFEST_SCHEMA)
        errors = sorted(validator.iter_errors(data), key=lambda err: list(err.path))
        if errors:
            raise SchemaError(f"Manifest schema violation: {errors[0].message}")
        return data

    required_keys = ("version", "repo_url", "sha256", "fingerprints")
    for key in required_keys:
        if key not in data:
            raise SchemaError(f"Manifest missing required field: {key}")

    version = data["version"]
    if type(version) is not int or version < 1:
        raise SchemaError("Manifest field 'version' must be an integer >= 1")

    repo_url = data["repo_url"]
    if not isinstance(repo_url, str) or not repo_url.strip():
        raise SchemaError("Manifest field 'repo_url' must be a non-empty string")

    try:
        normalize_sha256_hex(str(data["sha256"]))
    except VerificationError as exc:
        raise SchemaError(f"Manifest field 'sha256' invalid: {exc}") from exc

    fps = data["fingerprints"]
    if not isinstance(fps, list) or not fps:
        raise SchemaError("Manifest field 'fingerprints' must be a non-empty list")
    for fp in fps:
        try:
            normalize_sha256_hex(str(fp))
        except VerificationError as exc:
            raise SchemaError(f"Manifest field 'fingerprints' invalid: {exc}") from exc

    return data
