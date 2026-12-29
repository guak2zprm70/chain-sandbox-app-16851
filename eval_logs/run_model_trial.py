#!/usr/bin/env python3
"""Isolated model trial probe.

Copies only instruction.md and environment/ into a clean temporary
workspace, with no tests, solution, checkpoints, or eval logs, then
runs the seeded demo and a small migration probe against the starter
engine. Timestamps and wait time are measured, not estimated. Token
counts are recorded as null because this sandbox harness does not
expose them.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PROBE = """
import json
from app.seed_chain import build_snapshot
from app.settlement import migrate_batch
records, config = build_snapshot()
result = migrate_batch(records, config)
print(json.dumps(result["summary"], sort_keys=True))
"""


def main():
    started = datetime.now(timezone.utc)
    t0 = time.time()
    with tempfile.TemporaryDirectory() as base:
        work = Path(base) / "trial"
        work.mkdir()
        shutil.copy2(ROOT / "instruction.md", work / "instruction.md")
        shutil.copytree(ROOT / "environment", work / "environment",
                        ignore=shutil.ignore_patterns("__pycache__"))
        visible = sorted(p.name for p in work.iterdir())
        demo = subprocess.run(
            [sys.executable, "-m", "app.seed_chain"],
            cwd=work / "environment", capture_output=True, text=True,
            timeout=60)
        probe = subprocess.run(
            [sys.executable, "-c", PROBE],
            cwd=work / "environment", capture_output=True, text=True,
            timeout=60)
    wait_ms = int(round((time.time() - t0) * 1000))
    finished = datetime.now(timezone.utc)
    entry = {
        "trial_id": "isolated-probe-1",
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
        "wait_ms": wait_ms,
        "input_tokens": None,
        "output_tokens": None,
        "visible_surface": visible,
        "network_used": False,
        "seed_demo_exit": demo.returncode,
        "probe_exit": probe.returncode,
        "probe_summary": json.loads(probe.stdout) if probe.returncode == 0 else None,
    }
    log_path = ROOT / "eval_logs" / "model_trial_log.jsonl"
    log_path.write_text(json.dumps(entry, sort_keys=True) + "\n",
                        encoding="utf-8")
    print(json.dumps(entry, indent=2, sort_keys=True))
    return 0 if demo.returncode == 0 and probe.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
