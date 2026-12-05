import os
import sys
import unittest

try:
    import pytest  # type: ignore[import-not-found]
except ImportError:
    pytest = None

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for rel in (".", "core/lib/ultra", "core/lib/ultra/wildcards", "scripts"):
    path = os.path.join(REPO_ROOT, rel)
    if path not in sys.path:
        sys.path.insert(0, path)


class TestCheckpoint(unittest.TestCase):
    def test_checkpoint_import_without_pytest(self):
        import checkpoint  # noqa: F401

    @unittest.skipUnless(pytest is not None, "pytest not installed in active interpreter")
    def test_pytest_specific_case(self):
        self.assertIsNotNone(pytest)


if __name__ == "__main__":
    unittest.main()
