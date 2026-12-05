"""Shared pytest fixtures for tech-ref-portal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def sample_nodes_payload() -> list[dict[str, object]]:
    return [
        {
            "id": "@portal/compliance-core",
            "layer": "package",
            "path": "packages/compliance-core",
            "summary": "Core compliance helpers",
            "dependsOn": [],
        },
        {
            "id": "@portal/portal-web",
            "layer": "app",
            "path": "apps/portal-web",
            "summary": "Web portal",
            "dependsOn": ["@portal/compliance-core"],
        },
    ]


@pytest.fixture
def sample_portal_config_dict(sample_nodes_payload: list[dict[str, object]]) -> dict[str, object]:
    return {
        "portal_id": "trp-core-01",
        "name": "Tech Reference Portal",
        "version": "0.1.0",
        "debug": False,
        "tags": ["architecture", "pydantic", "dag"],
        "metadata": {
            "environment": "production",
            "owner": "bilbywilby",
        },
        "nodes": sample_nodes_payload,
    }


@pytest.fixture
def temp_payload_file(tmp_path: Path, sample_portal_config_dict: dict[str, object]) -> Path:
    file_path = tmp_path / "portal_config.json"
    file_path.write_text(json.dumps(sample_portal_config_dict, indent=2), encoding="utf-8")
    return file_path


@pytest.fixture
def invalid_portal_config_dict() -> dict[str, object]:
    return {
        "portal_id": "BAD_ID!",
        "name": "",
        "version": "not-semver",
        "debug": "not-a-bool",
    }
