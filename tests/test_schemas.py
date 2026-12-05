"""Unit and graph validation tests for tech-ref-portal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from portal.schemas import PortalConfigModel, PortalNodeModel
from scripts.validate_portal_graph import topological_build_order, validate_graph


@pytest.mark.unit
def test_portal_config_valid_parsing(sample_portal_config_dict: dict[str, object]) -> None:
    model = PortalConfigModel.model_validate(sample_portal_config_dict)
    assert model.portal_id == "trp-core-01"
    assert model.version == "0.1.0"
    assert model.debug is False
    assert len(model.nodes) == 2
    assert model.nodes[1].depends_on == ["@portal/compliance-core"]


@pytest.mark.unit
def test_portal_config_serialization(sample_portal_config_dict: dict[str, object]) -> None:
    model = PortalConfigModel.model_validate(sample_portal_config_dict)
    as_dict = model.model_dump(by_alias=True)
    assert as_dict["nodes"][1]["dependsOn"] == ["@portal/compliance-core"]

    as_json = model.model_dump_json()
    parsed = json.loads(as_json)
    assert parsed["portal_id"] == "trp-core-01"


@pytest.mark.unit
def test_portal_config_validation_failures(invalid_portal_config_dict: dict[str, object]) -> None:
    with pytest.raises(ValidationError) as exc_info:
        PortalConfigModel.model_validate(invalid_portal_config_dict)

    failed_fields = {err["loc"][0] for err in exc_info.value.errors() if err["loc"]}
    assert "portal_id" in failed_fields
    assert "name" in failed_fields
    assert "version" in failed_fields


@pytest.mark.unit
def test_file_payload_loading(temp_payload_file: Path) -> None:
    payload = json.loads(temp_payload_file.read_text(encoding="utf-8"))
    model = PortalConfigModel.model_validate(payload)
    assert model.metadata["owner"] == "bilbywilby"


@pytest.mark.integration
def test_graph_validator_rejects_package_to_app_and_cycles(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "packages/pkg-a"
    app_dir = tmp_path / "apps/app-a"
    pkg_dir.mkdir(parents=True)
    app_dir.mkdir(parents=True)

    nodes = [
        {
            "id": "@portal/pkg-a",
            "layer": "package",
            "path": "packages/pkg-a",
            "summary": "Package A",
            "dependsOn": ["@portal/app-a"],
        },
        {
            "id": "@portal/app-a",
            "layer": "app",
            "path": "apps/app-a",
            "summary": "App A",
            "dependsOn": [],
        },
    ]
    errors = validate_graph(nodes, repo_root=tmp_path)
    assert any("package cannot depend on app" in e for e in errors)
    assert topological_build_order(nodes, repo_root=tmp_path) == []


@pytest.mark.integration
def test_graph_validator_topological_order_with_real_dirs(tmp_path: Path) -> None:
    (tmp_path / "packages/base-pkg").mkdir(parents=True)
    (tmp_path / "apps/web-app").mkdir(parents=True)

    nodes = [
        {
            "id": "@portal/web-app",
            "layer": "app",
            "path": "apps/web-app",
            "summary": "Web app",
            "dependsOn": ["@portal/base-pkg"],
        },
        {
            "id": "@portal/base-pkg",
            "layer": "package",
            "path": "packages/base-pkg",
            "summary": "Base package",
            "dependsOn": [],
        },
    ]
    assert validate_graph(nodes, repo_root=tmp_path) == []
    assert topological_build_order(nodes, repo_root=tmp_path) == [
        "@portal/base-pkg",
        "@portal/web-app",
    ]
    PortalNodeModel.model_validate(nodes[1])
