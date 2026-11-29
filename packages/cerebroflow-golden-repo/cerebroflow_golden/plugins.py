from __future__ import annotations

from abc import ABC, abstractmethod
import importlib.util
from pathlib import Path
from typing import Any

from .errors import ConfigError, DeploymentError


class BasePlugin(ABC):
    """Abstract base class for Golden Repository pipeline exporters and validators."""

    name: str = "base"

    @abstractmethod
    def render(self, report: dict[str, Any]) -> str:
        """Formats a validated repository report into a string artifact."""


class ManifestAuditPlugin(BasePlugin):
    """Built-in exporter producing a deterministic summary report."""

    name = "manifest_audit"

    def render(self, report: dict[str, Any]) -> str:
        repo_url = str(report.get("repo_url", ""))
        version = report.get("version", "")
        sha256_hex = str(report.get("sha256", ""))
        status = str(report.get("status", "verified"))
        return (
            f"repo_url={repo_url} version={version} "
            f"sha256={sha256_hex} status={status}\n"
        )


def discover_plugins(extra_plugin_dir: Path | None = None) -> list[BasePlugin]:
    """Discovers built-in plugins and optional runtime plugins from output_plugins/*.py."""
    plugins: list[BasePlugin] = [ManifestAuditPlugin()]

    if extra_plugin_dir is None:
        return plugins

    if not extra_plugin_dir.exists():
        return plugins

    if not extra_plugin_dir.is_dir():
        raise ConfigError(f"Plugin path is not a directory: {extra_plugin_dir}")

    for path in sorted(extra_plugin_dir.glob("*.py")):
        if path.name.startswith("_"):
            continue
        module_name = f"cerebroflow_ext_plugin_{path.stem}"
        spec = importlib.util.spec_from_file_location(module_name, str(path))
        if spec is None or spec.loader is None:
            raise DeploymentError(f"Failed to load plugin spec from {path}")
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception as exc:  # noqa: BLE001
            raise DeploymentError(f"Plugin execution failed for {path}: {exc}") from exc

        plugin_cls = getattr(module, "Plugin", None)
        if isinstance(plugin_cls, type) and issubclass(plugin_cls, BasePlugin):
            plugins.append(plugin_cls())

    return plugins
