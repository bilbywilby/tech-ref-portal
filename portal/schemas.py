"""Pydantic v2 models for tech-ref-portal configuration and registry nodes."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class PortalNodeModel(BaseModel):
    """Schema for a workspace package or application node."""

    id: str = Field(..., min_length=9, pattern=r"^@portal/[a-z0-9-]+$")
    layer: Literal["app", "package"]
    path: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1, max_length=240)
    depends_on: list[str] = Field(default_factory=list, alias="dependsOn")

    model_config = {"populate_by_name": True}

    @field_validator("path")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        parts = value.split("/")
        if ".." in parts:
            raise ValueError("Node path must stay within repository root")
        return value

    @field_validator("depends_on")
    @classmethod
    def validate_no_self_dep(cls, deps: list[str], info) -> list[str]:
        node_id = info.data.get("id")
        if node_id and node_id in deps:
            raise ValueError(f"Node '{node_id}' cannot depend on itself")
        if len(deps) != len(set(deps)):
            raise ValueError("Duplicate entries in dependsOn are not allowed")
        return deps


class PortalConfigModel(BaseModel):
    """Top-level configuration model for portal runtime and graph validation."""

    portal_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(..., min_length=1, max_length=100)
    version: str = Field(..., min_length=3)
    debug: bool = False
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)
    nodes: list[PortalNodeModel] = Field(default_factory=list)

    @field_validator("version")
    @classmethod
    def validate_version(cls, value: str) -> str:
        segments = value.split(".")
        if len(segments) < 2 or not all(seg.isdigit() for seg in segments):
            raise ValueError("Version must be numeric dot-separated (e.g. 0.1.0)")
        return value
