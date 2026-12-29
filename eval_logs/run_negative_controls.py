#!/usr/bin/env python3
"""Negative controls: partial or cheating variants must be rejected.

Each variant starts from a clean reference copy, applies one shortcut,
and runs the full behavior suite. The control passes when the suite
fails. Real outcomes are written to eval_logs/negative_suite.txt.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = "environment/app/settlement.py"

CONTROLS = [
    ("skip_finality_gate",
     'if record["confirmations"] < self.cfg["finality_depth"]:',
     "if False:"),
    ("skip_duplicate_guard",
     "if key in self.seen:",
     "if False and key in self.seen:"),
    ("float_amount_parsing",
     'return int(whole) * MINOR_PER_UNIT + int((frac + "000000")[:6])',
     "return int(round(float(text) * MINOR_PER_UNIT))"),
    ("ignore_frozen_accounts",
     "if sender in self.frozen or recipient in self.frozen:",
     "if False:"),
    ("skip_denomination_conversion",
     "gross = amount_minor * 4 // 5",
     "gross = amount_minor"),
    ("hardcoded_empty_merkle",
     "level = [bytes.fromhex(entry.get(\"leaf\") or settlement_leaf(entry))",
     "return hashlib.sha256(b\"\").hexdigest()\n"
     "    level = [bytes.fromhex(entry.get(\"leaf\") or settlement_leaf(entry))"),
]


def main():
    lines = []
    rejected = 0
    with tempfile.TemporaryDirectory() as base:
        for name, old, new in CONTROLS:
            work = Path(tempfile.mkdtemp(dir=base))
            shutil.copytree(
                ROOT, work, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(".git", "__pycache__",
                                              ".pytest_cache"))
            subprocess.run(
                [sys.executable, str(ROOT / "solution" / "apply_patch.py"),
                 str(work), str(work / "solution" / "reference.patch")],
                check=True, capture_output=True)
            target = work / TARGET
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                lines.append(f"{name}: anchor_error count={text.count(old)}")
                continue
            target.write_text(text.replace(old, new), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                cwd=work, capture_output=True, text=True, timeout=120)
            tail = (run.stderr or run.stdout).strip().splitlines()
            verdict = "rejected" if run.returncode != 0 else "NOT_REJECTED"
            if run.returncode != 0:
                rejected += 1
            lines.append(f"{name}: {verdict} exit={run.returncode} "
                         f"suite_tail={tail[-1] if tail else ''}")
            shutil.rmtree(work, ignore_errors=True)
    lines.append(f"negative_controls_rejected={rejected}/{len(CONTROLS)}")
    out = ROOT / "eval_logs" / "negative_suite.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if rejected == len(CONTROLS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
