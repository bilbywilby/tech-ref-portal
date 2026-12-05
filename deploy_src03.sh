#!/usr/bin/env bash
set -euo pipefail
umask 077

mkdir -p fixtures tests
chmod 0700 fixtures tests

# 1. Toxic Fixture: Time-Barred Zombie Debt (42 Pa.C.S. § 5525(a) - 4-year SOL)
cat << 'JSON' > fixtures/zombie_debt.json
{
    "claim_id": "ZOMBIE-001",
    "pii": {
        "name": "John Doe",
        "ssn": "000-00-0001",
        "dob": "1980-01-01"
    },
    "provider_id": "PROV-LEGACY",
    "provider_type": "FORPROFIT",
    "date_of_service": "2017-05-20",
    "last_payment_date": null,
    "billed_amount": 1200.00,
    "paid_amount": 0.00,
    "is_emergency": false,
    "is_out_of_network": false,
    "has_financial_assistance_applied": false
}
JSON

# 2. Toxic Fixture: No Surprises Act Illegal Balance Billing (42 U.S.C. § 300gg-111)
cat << 'JSON' > fixtures/nsa_trap.json
{
    "claim_id": "NSA-TRAP-002",
    "pii": {
        "name": "Jane Smith",
        "ssn": "000-00-0002",
        "dob": "1992-06-15"
    },
    "provider_id": "PROV-OON-ER",
    "provider_type": "FORPROFIT",
    "date_of_service": "2025-11-10",
    "billed_amount": 15000.00,
    "paid_amount": 3000.00,
    "is_emergency": true,
    "is_out_of_network": true,
    "has_financial_assistance_applied": false
}
JSON

# 3. Toxic Fixture: IRS 501(r) Extraordinary Collection / Missing FAP Screening
cat << 'JSON' > fixtures/nonprofit_gap.json
{
    "claim_id": "NP-GAP-003",
    "pii": {
        "name": "Bob Brown",
        "ssn": "000-00-0003",
        "dob": "1975-12-25"
    },
    "provider_id": "PROV-NONPROFIT-HOSP",
    "provider_type": "NONPROFIT",
    "date_of_service": "2026-01-05",
    "billed_amount": 8000.00,
    "paid_amount": 2000.00,
    "is_emergency": false,
    "is_out_of_network": false,
    "has_financial_assistance_applied": false
}
JSON

chmod 0600 fixtures/*.json

# 4. Deterministic Pytest + CLI Runner (Zero-Dependency Stdlib + Pytest Compatible)
cat << 'PYEOF' > tests/test_audit_pipeline.py
import hashlib
import hmac
import json
import os
from datetime import date
from pathlib import Path
from src.schema import PIISanitizer, ClaimRecord, ProviderType
from src.audit_engine import AuditEngine

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "fixtures"

def get_salt() -> bytes:
    env_salt = os.environ.get("KEYSTONE_HMAC_SALT")
    if env_salt:
        return env_salt.encode("utf-8")
    return os.urandom(32)

def load_record(filename: str, sanitizer: PIISanitizer) -> tuple[ClaimRecord, str]:
    raw_text = (FIXTURES_DIR / filename).read_text(encoding="utf-8")
    raw_data = json.loads(raw_text)
    raw_ssn = raw_data["pii"]["ssn"]
    token = sanitizer.sanitize(raw_ssn)
    record = ClaimRecord(
        claim_id=raw_data["claim_id"],
        patient_token=token,
        provider_id=raw_data["provider_id"],
        provider_type=ProviderType[raw_data["provider_type"]],
        date_of_service=date.fromisoformat(raw_data["date_of_service"]),
        billed_amount=raw_data["billed_amount"],
        paid_amount=raw_data["paid_amount"],
        is_emergency=raw_data["is_emergency"],
        is_out_of_network=raw_data["is_out_of_network"],
        has_financial_assistance_applied=raw_data["has_financial_assistance_applied"],
    )
    return record, raw_ssn

def test_toxic_fixtures_and_pii_isolation():
    salt = get_salt()
    sanitizer = PIISanitizer(salt)
    engine = AuditEngine()

    expected_rules = {
        "zombie_debt.json": ("ZOMBIE-001", True),
        "nsa_trap.json": ("NSA-TRAP-002", False),
        "nonprofit_gap.json": ("NP-GAP-003", False),
    }

    for fname, (expected_id, expected_time_barred) in expected_rules.items():
        record, raw_ssn = load_record(fname, sanitizer)
        result = engine.audit_claim(record)

        assert result.claim_id == expected_id
        assert result.is_time_barred is expected_time_barred
        assert len(result.violations) >= 1, f"{fname} passed without triggering a violation"

        # Verify raw PII never leaks into serialized audit output
        serialized = repr(result) + str(vars(result))
        assert raw_ssn not in serialized, f"PII leak detected in {fname} audit result"
        assert len(record.patient_token) == 64

if __name__ == "__main__":
    test_toxic_fixtures_and_pii_isolation()
    print("[OK] All SRC-03 toxic fixtures triggered statutory flags with zero PII leakage.")
PYEOF

chmod 0600 tests/test_audit_pipeline.py
