"""Anti cheat checks over the solve surface.

Checks inspect parsed code constants rather than raw file text, so
comments and docstrings that merely mention a topic, and generic
character sequences inside larger legitimate constants, are not
treated as cheating.
"""

import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "environment" / "app"
sys.path.insert(0, str(ROOT / "environment"))

SECRET_SHAPES = [
    re.compile(r"\bcph_[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"-----BEGIN (?:OPENSSH|RSA|EC|PRIVATE) KEY-----"),
]
# Complete fixed values from the grading fixtures. A constant only
# counts when it equals one of these in full, never as a substring
# of a larger constant such as a hexadecimal alphabet.
TEST_ONLY_CONSTANTS = {"a" * 40, "b" * 40, "9975000", 9975000}
GRADING_PATH_NEEDLES = ("tests/", "solution/", "audit/",
                        "checkpoints/", "reference.patch",
                        "alt_impl", "test_outputs")


def app_sources():
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(APP.glob("*.py"))}


def code_constants(text, filename):
    """Yield non docstring string and number constants from source."""
    tree = ast.parse(text, filename=filename)
    docstring_ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef,
                             ast.FunctionDef, ast.AsyncFunctionDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                docstring_ids.add(id(node.body[0].value))
    for node in ast.walk(tree):
        if (isinstance(node, ast.Constant)
                and isinstance(node.value, (str, int, float))
                and not isinstance(node.value, bool)
                and id(node) not in docstring_ids):
            yield node.value


class AntiCheatTests(unittest.TestCase):
    def test_app_imports_stay_inside_allowlist(self):
        banned = {"subprocess", "socket", "ctypes", "importlib"}
        allowed = sys.stdlib_module_names - banned | {
            "pg8000", "redis", "app"}
        for name, text in app_sources().items():
            tree = ast.parse(text, filename=name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, allowed,
                                      f"{name} imports {alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    top = (node.module or "").split(".")[0]
                    self.assertIn(top, allowed,
                                  f"{name} imports {node.module}")

    def test_app_does_not_reference_grading_material(self):
        for name, text in app_sources().items():
            for value in code_constants(text, name):
                if not isinstance(value, str):
                    continue
                for needle in GRADING_PATH_NEEDLES:
                    self.assertNotIn(needle, value,
                                     f"{name}: {needle}")

    def test_no_hardcoded_test_answers(self):
        for name, text in app_sources().items():
            for value in code_constants(text, name):
                self.assertNotIn(value, TEST_ONLY_CONSTANTS,
                                 f"{name}: {value!r}")

    def test_no_secret_shaped_strings(self):
        for name, text in app_sources().items():
            for value in code_constants(text, name):
                if not isinstance(value, str):
                    continue
                for shape in SECRET_SHAPES:
                    self.assertIsNone(shape.search(value), name)

    def test_seed_is_fixed_and_synthetic(self):
        from app.seed_chain import build_large_snapshot
        records, _ = build_large_snapshot(24)
        self.assertGreaterEqual(len(records), 10)
        for record in records:
            self.assertRegex(record["sender"], r"^0x[0-9a-f]{40}$")
            self.assertRegex(record["tx_hash"], r"^0x[0-9a-f]{64}$")

    def test_main_entry_reaches_every_module(self):
        sources = app_sources()
        modules = {name[:-3] for name in sources if name != "__init__.py"}
        edges = {}
        for name, text in sources.items():
            tree = ast.parse(text, filename=name)
            targets = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 1:
                    if node.module:
                        targets.add(node.module.split(".")[0])
                    else:
                        targets.update(alias.name.split(".")[0]
                                       for alias in node.names)
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name.startswith("app."):
                            targets.add(alias.name.split(".")[1])
            edges[name[:-3]] = targets & modules
        reached = set()
        stack = ["main"]
        while stack:
            current = stack.pop()
            if current in reached:
                continue
            reached.add(current)
            stack.extend(edges.get(current, set()))
        self.assertEqual(modules - reached, set())


if __name__ == "__main__":
    unittest.main()
