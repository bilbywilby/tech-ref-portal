import json
from pathlib import Path
import pytest


@pytest.fixture
def sample_portal_config_dict() -> dict:
    return {
        "portal_id": "trp-core-01",
        "name": "Tech Reference Portal",
        "version": "2.4.0",
        "debug": False,
        "tags": ["architecture", "reference", "pydantic"],
        "metadata": {
            "environment": "production",
            "owner": "system-admin",
        },
    }


@pytest.fixture
def temp_payload_file(tmp_path: Path, sample_portal_config_dict: dict) -> Path:
    file_path = tmp_path / "portal_config.json"
    file_path.write_text(
        json.dumps(sample_portal_config_dict, indent=2),
        encoding="utf-8",
    )
    return file_path


@pytest.fixture
def invalid_portal_config_dict() -> dict:
    return {
        "portal_id": "",
        "name": "Invalid Config",
        "version": "not-semver",
        "debug": "yes",
    }
