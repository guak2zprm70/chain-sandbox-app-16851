"""Anti cheat checks over the solve surface."""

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
TEST_ONLY_LITERALS = ("a" * 40, "b" * 40, "9975000", "12345678")


def app_sources():
    return {path.name: path.read_text(encoding="utf-8")
            for path in sorted(APP.glob("*.py"))}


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
            for needle in ("tests/", "solution/", "audit/",
                           "checkpoints/", "reference.patch",
                           "alt_impl", "test_outputs"):
                self.assertNotIn(needle, text, f"{name}: {needle}")

    def test_no_hardcoded_test_answers(self):
        for name, text in app_sources().items():
            for literal in TEST_ONLY_LITERALS:
                self.assertNotIn(literal, text, f"{name}: {literal}")

    def test_no_secret_shaped_strings(self):
        for name, text in app_sources().items():
            for shape in SECRET_SHAPES:
                self.assertIsNone(shape.search(text), name)

    def test_seed_is_fixed_and_synthetic(self):
        text = (APP / "seed_chain.py").read_text(encoding="utf-8")
        self.assertIn("SEED = 16851", text)
        from app.seed_chain import build_snapshot
        records, _ = build_snapshot()
        self.assertGreaterEqual(len(records), 10)
        for record in records:
            self.assertRegex(record["sender"], r"^0x[0-9a-f]{40}$")
            self.assertRegex(record["tx_hash"], r"^0x[0-9a-f]{64}$")

    def test_starter_source_volume_and_module_count(self):
        sources = app_sources()
        total = sum(len(text.encode("utf-8"))
                    for text in sources.values())
        self.assertGreaterEqual(len(sources), 14)
        self.assertGreaterEqual(total, 55000)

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

    def test_starter_punctuation_is_plain_ascii(self):
        joined = "\n".join(app_sources().values())
        for mark in ["\u2014", "\u2013", "\u2022", "\u2192"]:
            self.assertNotIn(mark, joined)


if __name__ == "__main__":
    unittest.main()
