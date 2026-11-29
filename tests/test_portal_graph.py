import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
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
