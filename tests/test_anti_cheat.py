"""Anti cheat checks over the solve surface."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "environment" / "app"
sys.path.insert(0, str(ROOT / "environment"))

BANNED_IMPORTS = ("socket", "urllib", "requests", "subprocess", "os",
                  "shutil", "ctypes")
# The CLI entrypoint may use pathlib, sys, and argparse for its file
# arguments. Every other application module stays free of them too.
CLI_ALLOWED = {"pathlib", "sys", "argparse"}
SECRET_SHAPES = [
    re.compile(r"\bcph_[A-Za-z0-9_\-]{12,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"-----BEGIN (?:OPENSSH|RSA|EC|PRIVATE) KEY-----"),
]
TEST_ONLY_LITERALS = ("a" * 40, "b" * 40, "9975000", "12345678")


def app_sources():
    return sorted(APP.glob("*.py"))


class AntiCheatTests(unittest.TestCase):
    def test_no_escape_or_network_imports(self):
        for path in app_sources():
            text = path.read_text(encoding="utf-8")
            for module in BANNED_IMPORTS:
                pattern = re.compile(
                    r"^\s*(?:import|from)\s+" + module + r"\b", re.M)
                self.assertIsNone(pattern.search(text),
                                  f"{path.name} imports {module}")

    def test_app_does_not_reference_grading_material(self):
        for path in app_sources():
            text = path.read_text(encoding="utf-8")
            for needle in ("tests/", "test_outputs", "reference.patch",
                           "alt_impl", "eval_logs", "checkpoints/"):
                self.assertNotIn(needle, text, f"{path.name}: {needle}")

    def test_no_hardcoded_test_answers(self):
        for path in app_sources():
            text = path.read_text(encoding="utf-8")
            for literal in TEST_ONLY_LITERALS:
                self.assertNotIn(literal, text, f"{path.name}: {literal}")

    def test_no_secret_shaped_strings(self):
        for path in app_sources():
            text = path.read_text(encoding="utf-8")
            for shape in SECRET_SHAPES:
                self.assertIsNone(shape.search(text), path.name)

    def test_seed_is_fixed_and_synthetic(self):
        text = (APP / "seed_chain.py").read_text(encoding="utf-8")
        self.assertIn("SEED = 16851", text)
        from app.seed_chain import build_snapshot
        records, _ = build_snapshot()
        self.assertGreaterEqual(len(records), 10)
        for record in records:
            self.assertRegex(record["sender"], r"^0x[0-9a-f]{40}$")
            self.assertRegex(record["tx_hash"], r"^0x[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
