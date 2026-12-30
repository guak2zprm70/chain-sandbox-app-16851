#!/usr/bin/env python3
"""Negative controls: partial or cheating variants must be rejected.

Each variant starts from a clean reference copy, applies one
shortcut, and runs the full suite. The control passes when the suite
fails. Outcomes land in audit/negative_controls.txt unless
--out-dir points elsewhere.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CONTROLS = [
    ("skip_finality_gate", "environment/app/settlement.py",
     'if record["confirmations"] < self.cfg["finality_depth"]:',
     "if False:"),
    ("skip_duplicate_guard", "environment/app/settlement.py",
     'if verdict == "duplicate":', "if False:"),
    ("float_amount_parsing", "environment/app/amounts.py",
     "return int(whole) * MINOR_PER_UNIT + fraction",
     "return int(round(float(text) * MINOR_PER_UNIT))"),
    ("ignore_frozen_accounts", "environment/app/settlement.py",
     "if sender in self.frozen or recipient in self.frozen:",
     "if False:"),
    ("skip_denomination_conversion", "environment/app/fees.py",
     "gross = amount_minor * LEG_NUMERATOR // LEG_DENOMINATOR",
     "gross = amount_minor"),
    ("hardcoded_empty_merkle", "environment/app/merkle.py",
     "    level = [bytes.fromhex(leaf) for leaf in leaves_of(settlements)]",
     "    return EMPTY_ROOT\n"
     "    level = [bytes.fromhex(leaf) for leaf in leaves_of(settlements)]"),
]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="run_negative_controls")
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    lines = []
    rejected = 0
    with tempfile.TemporaryDirectory() as base:
        for name, relative, old, new in CONTROLS:
            work = Path(tempfile.mkdtemp(dir=base))
            shutil.copytree(
                ROOT, work, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(".git", "__pycache__",
                                              ".pytest_cache"))
            subprocess.run(
                [sys.executable, "-B",
                 str(ROOT / "solution" / "apply_patch.py"),
                 str(work), str(work / "solution" / "reference.patch")],
                check=True, capture_output=True)
            target = work / relative
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                lines.append(
                    f"{name}: anchor_error count={text.count(old)}")
                continue
            target.write_text(text.replace(old, new), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover",
                 "-s", "tests"],
                cwd=work, capture_output=True, text=True, timeout=180)
            tail = (run.stderr or run.stdout).strip().splitlines()
            verdict = "rejected" if run.returncode != 0 else "NOT_REJECTED"
            if run.returncode != 0:
                rejected += 1
            lines.append(f"{name}: {verdict} exit={run.returncode} "
                         f"suite_tail={tail[-1] if tail else ''}")
            shutil.rmtree(work, ignore_errors=True)
    lines.append(f"negative_controls_rejected={rejected}/{len(CONTROLS)}")
    out_dir = Path(args.out_dir) if args.out_dir else ROOT / "audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "negative_controls.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if rejected == len(CONTROLS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
