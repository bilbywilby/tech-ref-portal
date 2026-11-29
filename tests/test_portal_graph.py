import tempfile
import sys
import subprocess
import json
import unittest
from pathlib import Path
from pathlib import Path as _Path
ROOT = _Path(__file__).resolve().parents[1]

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))
from validate_portal_graph import parse_registry_nodes, validate_graph


class TestPortalGraph(unittest.TestCase):
    def test_valid_acyclic_graph_passes(self) -> None:
        nodes = [
            {"id": "pkg-a", "layer": "package", "dependsOn": []},
            {"id": "app-a", "layer": "app", "dependsOn": ["pkg-a"]},
        ]
        self.assertEqual(validate_graph(nodes), [])

    def test_cycle_is_rejected(self) -> None:
        nodes = [
            {"id": "pkg-a", "layer": "package", "dependsOn": ["pkg-b"]},
            {"id": "pkg-b", "layer": "package", "dependsOn": ["pkg-a"]},
        ]
        errs = validate_graph(nodes)
        self.assertTrue(any("cycle detected" in e for e in errs))

    def test_package_depending_on_app_is_rejected(self) -> None:
        nodes = [
            {"id": "app-a", "layer": "app", "dependsOn": []},
            {"id": "pkg-a", "layer": "package", "dependsOn": ["app-a"]},
        ]
        errs = validate_graph(nodes)
        self.assertTrue(any("cannot depend on app node" in e for e in errs))

    def test_live_portal_registry_paths_and_edges(self) -> None:
        reg_path = REPO_ROOT / "packages/portal-registry/src/index.ts"
        nodes = parse_registry_nodes(reg_path.read_text(encoding="utf-8"))
        self.assertEqual(len(nodes), 4)
        self.assertEqual(validate_graph(nodes, repo_root=REPO_ROOT), [])

    def test_pre_commit_hook_rejects_cyclic_graph(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        registry_src = repo_root / "packages" / "portal-registry" / "src" / "index.ts"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())
        self.assertTrue(registry_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "resilience-sync").mkdir(parents=True, exist_ok=True)
            (repo_dir / "apps" / "portal-web").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            cyclic_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Cyclic dependency into resilience-sync",\n'
                '    dependsOn: ["@portal/resilience-sync"],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/resilience-sync",\n'
                '    layer: "package",\n'
                '    path: "packages/resilience-sync",\n'
                '    summary: "Cyclic dependency back into compliance-core",\n'
                '    dependsOn: ["@portal/compliance-core"],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                cyclic_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_package_depending_on_app(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)
            (repo_dir / "apps" / "portal-web").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            invalid_layer_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Invalid package dependency on app",\n'
                '    dependsOn: ["@portal/portal-web"],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/portal-web",\n'
                '    layer: "app",\n'
                '    path: "apps/portal-web",\n'
                '    summary: "Web app node",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                invalid_layer_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_app_depending_on_app(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "apps" / "portal-web").mkdir(parents=True, exist_ok=True)
            (repo_dir / "apps" / "admin-web").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            invalid_app_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/portal-web",\n'
                '    layer: "app",\n'
                '    path: "apps/portal-web",\n'
                '    summary: "Invalid app dependency on another app",\n'
                '    dependsOn: ["@portal/admin-web"],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/admin-web",\n'
                '    layer: "app",\n'
                '    path: "apps/admin-web",\n'
                '    summary: "Secondary app node",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                invalid_app_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_missing_node_path(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            missing_path_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/missing-pkg",\n'
                '    layer: "package",\n'
                '    path: "packages/does-not-exist",\n'
                '    summary: "Missing directory on disk",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                missing_path_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_unknown_dependency(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            unknown_dep_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Lists an unregistered dependency ID",\n'
                '    dependsOn: ["@portal/nonexistent-dep"],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                unknown_dep_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_malformed_registry(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            malformed_registry = (
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  { id: "@portal/broken", layer: "package", path: "packages/broken", dependsOn: [\n'
                '<<< UNTERMINATED MALFORMED REGISTRY >>>\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                malformed_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_duplicate_node_id(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "resilience-sync").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            duplicate_id_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "First node with duplicate ID",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/resilience-sync",\n'
                '    summary: "Duplicate node ID",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                duplicate_id_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_self_dependency(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            self_dep_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Self-referencing dependency edge",\n'
                '    dependsOn: ["@portal/compliance-core"],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                self_dep_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_missing_required_node_fields(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        variants = [
            ('missing_id', '  {\n    layer: "package",\n    path: "packages/compliance-core",\n    dependsOn: [],\n  },\n'),
            ('missing_layer', '  {\n    id: "@portal/compliance-core",\n    path: "packages/compliance-core",\n    dependsOn: [],\n  },\n'),
            ('missing_path', '  {\n    id: "@portal/compliance-core",\n    layer: "package",\n    dependsOn: [],\n  },\n'),
        ]

        for label, entry_body in variants:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmpdir:
                repo_dir = Path(tmpdir)
                (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
                (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
                (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
                (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)

                hook_copy = repo_dir / ".githooks" / "pre-commit"
                hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
                hook_copy.chmod(0o755)

                (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                    validator_src.read_text(encoding="utf-8"), encoding="utf-8"
                )

                registry_text = (
                    'export interface PortalNodeDescriptor {\n'
                    '  id: string;\n'
                    '  layer: "app" | "package";\n'
                    '  path: string;\n'
                    '  summary: string;\n'
                    '  dependsOn: string[];\n'
                    '}\n\n'
                    'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                    + entry_body
                    + '];\n'
                )
                (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                    registry_text, encoding="utf-8"
                )

                subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
                proc = subprocess.run(
                    [str(hook_copy)],
                    cwd=repo_dir,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(proc.returncode, 0, msg=f"{label}: {proc.stdout} {proc.stderr}")

    def test_pre_commit_hook_rejects_invalid_layer(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            invalid_layer_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "service",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Invalid layer value outside app or package",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                invalid_layer_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_duplicate_dependency(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "shared-types").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            dup_dep_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Lists duplicate dependency IDs",\n'
                '    dependsOn: ["@portal/shared-types", "@portal/shared-types"],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/shared-types",\n'
                '    layer: "package",\n'
                '    path: "packages/shared-types",\n'
                '    summary: "Shared type definitions",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                dup_dep_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0)

    def test_pre_commit_hook_rejects_empty_or_missing_portal_nodes(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        header = (
            'export interface PortalNodeDescriptor {\n'
            '  id: string;\n'
            '  layer: "app" | "package";\n'
            '  path: string;\n'
            '  summary: string;\n'
            '  dependsOn: string[];\n'
            '}\n\n'
        )
        variants = [
            ('empty_portal_nodes', header + 'export const PORTAL_NODES: PortalNodeDescriptor[] = [];\n'),
            ('missing_portal_nodes', header + 'export const PORTAL_REGISTRY_VERSION = 1;\n'),
        ]

        for label, registry_text in variants:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmpdir:
                repo_dir = Path(tmpdir)
                (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
                (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
                (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)

                hook_copy = repo_dir / ".githooks" / "pre-commit"
                hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
                hook_copy.chmod(0o755)

                (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                    validator_src.read_text(encoding="utf-8"), encoding="utf-8"
                )
                (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                    registry_text, encoding="utf-8"
                )

                subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
                proc = subprocess.run(
                    [str(hook_copy)],
                    cwd=repo_dir,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(proc.returncode, 0, msg=f"{label}: {proc.stdout} {proc.stderr}")

    def test_pre_commit_hook_rejects_missing_registry_file(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0, msg=f"{proc.stdout} {proc.stderr}")

    def test_pre_commit_hook_rejects_missing_target_directory(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            missing_dir_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Target directory absent on disk",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                missing_dir_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0, msg=f"{proc.stdout} {proc.stderr}")

    def test_pre_commit_hook_allows_valid_dag_with_existing_paths(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "shared-types").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "compliance-core").mkdir(parents=True, exist_ok=True)
            (repo_dir / "apps" / "portal-web").mkdir(parents=True, exist_ok=True)

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            valid_dag_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/shared-types",\n'
                '    layer: "package",\n'
                '    path: "packages/shared-types",\n'
                '    summary: "Shared primitive types",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Compliance validation logic",\n'
                '    dependsOn: ["@portal/shared-types"],\n'
                '  },\n'
                '  {\n'
                '    id: "@portal/portal-web",\n'
                '    layer: "app",\n'
                '    path: "apps/portal-web",\n'
                '    summary: "Portal web application",\n'
                '    dependsOn: ["@portal/shared-types", "@portal/compliance-core"],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                valid_dag_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"{proc.stdout} {proc.stderr}")

    def test_pre_commit_hook_rejects_regular_file_at_node_path(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        with tempfile.TemporaryDirectory() as tmpdir:
            repo_dir = Path(tmpdir)
            (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
            (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
            (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)

            regular_file = repo_dir / "packages" / "compliance-core"
            regular_file.write_text("not a workspace directory\n", encoding="utf-8")

            hook_copy = repo_dir / ".githooks" / "pre-commit"
            hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
            hook_copy.chmod(0o755)

            (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                validator_src.read_text(encoding="utf-8"), encoding="utf-8"
            )

            file_path_registry = (
                'export interface PortalNodeDescriptor {\n'
                '  id: string;\n'
                '  layer: "app" | "package";\n'
                '  path: string;\n'
                '  summary: string;\n'
                '  dependsOn: string[];\n'
                '}\n\n'
                'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                '  {\n'
                '    id: "@portal/compliance-core",\n'
                '    layer: "package",\n'
                '    path: "packages/compliance-core",\n'
                '    summary: "Path points to a regular file",\n'
                '    dependsOn: [],\n'
                '  },\n'
                '];\n'
            )
            (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                file_path_registry, encoding="utf-8"
            )

            subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
            proc = subprocess.run(
                [str(hook_copy)],
                cwd=repo_dir,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0, msg=f"{proc.stdout} {proc.stderr}")

    def test_pre_commit_hook_rejects_path_escape_and_non_list_depends_on(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        hook_src = repo_root / ".githooks" / "pre-commit"
        validator_src = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(hook_src.is_file())
        self.assertTrue(validator_src.is_file())

        header = (
            'export interface PortalNodeDescriptor {\n'
            '  id: string;\n'
            '  layer: "app" | "package";\n'
            '  path: string;\n'
            '  summary: string;\n'
            '  dependsOn: string[];\n'
            '}\n\n'
        )
        cases = [
            (
                'path_escape',
                header
                + 'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                + '  {\n'
                + '    id: "@portal/escape-pkg",\n'
                + '    layer: "package",\n'
                + '    path: "../../outside-root",\n'
                + '    summary: "Escapes repo root",\n'
                + '    dependsOn: [],\n'
                + '  },\n'
                + '];\n',
            ),
            (
                'non_list_depends_on',
                header
                + 'export const PORTAL_NODES: PortalNodeDescriptor[] = [\n'
                + '  {\n'
                + '    id: "@portal/bad-deps",\n'
                + '    layer: "package",\n'
                + '    path: "packages/bad-deps",\n'
                + '    summary: "Non-list dependsOn",\n'
                + '    dependsOn: "@portal/other",\n'
                + '  },\n'
                + '];\n',
            ),
        ]

        for label, registry_text in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmpdir:
                parent_dir = Path(tmpdir)
                outside_dir = parent_dir / "outside-root"
                outside_dir.mkdir(parents=True, exist_ok=True)
                repo_dir = parent_dir / "workspace" / "repo"
                (repo_dir / ".githooks").mkdir(parents=True, exist_ok=True)
                (repo_dir / "scripts").mkdir(parents=True, exist_ok=True)
                (repo_dir / "packages" / "portal-registry" / "src").mkdir(parents=True, exist_ok=True)
                (repo_dir / "packages" / "bad-deps").mkdir(parents=True, exist_ok=True)

                hook_copy = repo_dir / ".githooks" / "pre-commit"
                hook_copy.write_text(hook_src.read_text(encoding="utf-8"), encoding="utf-8")
                hook_copy.chmod(0o755)

                (repo_dir / "scripts" / "validate_portal_graph.py").write_text(
                    validator_src.read_text(encoding="utf-8"), encoding="utf-8"
                )
                (repo_dir / "packages" / "portal-registry" / "src" / "index.ts").write_text(
                    registry_text, encoding="utf-8"
                )

                subprocess.run(["git", "init", "-q"], cwd=repo_dir, check=True)
                proc = subprocess.run(
                    [str(hook_copy)],
                    cwd=repo_dir,
                    capture_output=True,
                    text=True,
                )
                self.assertNotEqual(proc.returncode, 0, msg=f"{label}: {proc.stdout} {proc.stderr}")

    def test_topological_build_order_deterministic_and_empty_on_invalid(self) -> None:
        from validate_portal_graph import topological_build_order

        nodes_a = [
            {"id": "@portal/portal-web", "layer": "app", "path": "apps/portal-web", "dependsOn": ["@portal/compliance-core", "@portal/resilience-sync"]},
            {"id": "@portal/compliance-core", "layer": "package", "path": "packages/compliance-core", "dependsOn": ["@portal/shared-types"]},
            {"id": "@portal/resilience-sync", "layer": "package", "path": "packages/resilience-sync", "dependsOn": ["@portal/shared-types"]},
            {"id": "@portal/shared-types", "layer": "package", "path": "packages/shared-types", "dependsOn": []},
        ]
        nodes_b = list(reversed(nodes_a))
        order_a = topological_build_order(nodes_a)
        order_b = topological_build_order(nodes_b)
        self.assertEqual(order_a, order_b)
        self.assertEqual(
            order_a,
            ["@portal/shared-types", "@portal/compliance-core", "@portal/resilience-sync", "@portal/portal-web"],
        )

        invalid_nodes = [
            {"id": "@portal/pkg-a", "layer": "package", "path": "packages/pkg-a", "dependsOn": ["@portal/app-b"]},
            {"id": "@portal/app-b", "layer": "app", "path": "apps/app-b", "dependsOn": []},
        ]
        self.assertEqual(topological_build_order(invalid_nodes), [])

    def test_cli_prints_deterministic_build_order_json(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        script_path = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(script_path.is_file())

        proc_a = subprocess.run(
            ["python3", str(script_path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        proc_b = subprocess.run(
            ["python3", str(script_path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        payload_a = json.loads(proc_a.stdout)
        payload_b = json.loads(proc_b.stdout)

        self.assertTrue(payload_a.get("ok"))
        self.assertEqual(payload_a.get("errors"), [])
        self.assertIn("buildOrder", payload_a)
        self.assertIsInstance(payload_a["buildOrder"], list)
        self.assertEqual(len(payload_a["buildOrder"]), payload_a.get("nodeCount"))
        self.assertEqual(payload_a["buildOrder"], payload_b["buildOrder"])

    def test_reverse_deps_and_cycle_path_reporting(self) -> None:
        from validate_portal_graph import compute_reverse_deps, detect_cycle_path

        dag = {
            "@portal/core": set(),
            "@portal/sync": {"@portal/core"},
            "@portal/web": {"@portal/core", "@portal/sync"},
        }
        rev = compute_reverse_deps(dag)
        self.assertEqual(rev["@portal/core"], {"@portal/sync", "@portal/web"})
        self.assertEqual(rev["@portal/sync"], {"@portal/web"})
        self.assertEqual(rev["@portal/web"], set())
        self.assertIsNone(detect_cycle_path(dag))

        cyclic = {
            "a": {"b"},
            "b": {"c"},
            "c": {"a"},
        }
        cycle = detect_cycle_path(cyclic)
        self.assertIsNotNone(cycle)
        self.assertEqual(cycle[0], cycle[-1])

    def test_cli_json_includes_dependents_and_cycle_when_present(self) -> None:
        from validate_portal_graph import compute_reverse_deps, detect_cycle_path

        rev = compute_reverse_deps({
            "@portal/core": set(),
            "@portal/web": {"@portal/core"},
        })
        self.assertEqual(sorted(rev["@portal/core"]), ["@portal/web"])
        self.assertEqual(sorted(rev["@portal/web"]), [])

        cycle = detect_cycle_path({
            "a": {"b"},
            "b": {"c"},
            "c": {"a"},
        })
        self.assertIsNotNone(cycle)
        self.assertEqual(cycle[0], cycle[-1])

    def test_cli_json_dependents_and_cycle_via_subprocess(self) -> None:
        repo_root = globals().get("ROOT") or Path(__file__).resolve().parents[1]
        script_path = repo_root / "scripts" / "validate_portal_graph.py"
        self.assertTrue(script_path.is_file())

        valid_proc = subprocess.run(
            ["python3", str(script_path)],
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=True,
        )
        valid_payload = json.loads(valid_proc.stdout)
        self.assertTrue(valid_payload.get("ok"))
        self.assertIn("dependents", valid_payload)
        self.assertIsInstance(valid_payload["dependents"], dict)
        self.assertNotIn("cycle", valid_payload)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            reg_dir = tmp_root / "packages" / "portal-registry" / "src"
            for rel in ("packages/pkg-a", "packages/pkg-b", "packages/pkg-c"):
                (tmp_root / rel).mkdir(parents=True, exist_ok=True)
            reg_dir.mkdir(parents=True, exist_ok=True)
            (reg_dir / "index.ts").write_text(
                "export const PORTAL_NODES = [\n"
                "  { id: \"@portal/pkg-a\", layer: \"package\", path: \"packages/pkg-a\", dependsOn: [\"@portal/pkg-b\"] },\n"
                "  { id: \"@portal/pkg-b\", layer: \"package\", path: \"packages/pkg-b\", dependsOn: [\"@portal/pkg-c\"] },\n"
                "  { id: \"@portal/pkg-c\", layer: \"package\", path: \"packages/pkg-c\", dependsOn: [\"@portal/pkg-a\"] },\n"
                "];\n",
                encoding="utf-8",
            )
            # Copy or link scripts/validate_portal_graph.py into temp workspace if relative path is used
            tmp_script = tmp_root / "scripts" / "validate_portal_graph.py"
            tmp_script.parent.mkdir(parents=True, exist_ok=True)
            tmp_script.write_text(script_path.read_text(encoding="utf-8"), encoding="utf-8")

            cyclic_proc = subprocess.run(
                ["python3", str(tmp_script)],
                cwd=tmp_root,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(cyclic_proc.returncode, 0)
            combined_out = cyclic_proc.stdout.strip() or cyclic_proc.stderr.strip()
            json_lines = [line for line in combined_out.splitlines() if line.lstrip().startswith("{")]
            self.assertTrue(json_lines, msg=f"Expected JSON output, got stdout={cyclic_proc.stdout!r} stderr={cyclic_proc.stderr!r}")
            cyclic_payload = json.loads(json_lines[-1])
            self.assertFalse(cyclic_payload.get("ok", True))
            self.assertIn("cycle", cyclic_payload)
            self.assertTrue(cyclic_payload["cycle"])


    def test_workbench_module_and_export(self) -> None:
        workbench_file = ROOT / "apps" / "portal-web" / "src" / "workbench.tsx"
        index_file = ROOT / "apps" / "portal-web" / "src" / "index.ts"
        self.assertTrue(workbench_file.is_file())
        self.assertIn("export function PortalWorkbench", workbench_file.read_text(encoding="utf-8"))
        self.assertTrue(index_file.is_file())
        self.assertIn('export { PortalWorkbench } from "./workbench";', index_file.read_text(encoding="utf-8"))

    def test_pre_commit_graph_sentry_hook(self) -> None:
        hook_path = ROOT / ".githooks" / "pre-commit"
        self.assertTrue(hook_path.is_file())
        hook_text = hook_path.read_text(encoding="utf-8")
        self.assertIn("scripts/validate_portal_graph.py", hook_text)

if __name__ == "__main__":
    unittest.main()