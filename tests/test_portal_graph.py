import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate_portal_graph import validate_graph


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


if __name__ == "__main__":
    unittest.main()
