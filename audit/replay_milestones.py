#!/usr/bin/env python3
"""Replay every milestone checkpoint against the current tree.

Run inside a copy where the reference patch is applied. Each
checkpoint carries its probe records and the expected summary. Any
drift fails the replay.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "environment"))

from app.settlement import CheckpointedMigrator, migrate_batch, reconcile


def check(milestone):
    started = time.perf_counter()
    folder = ROOT / milestone["checkpoint"]
    spec = json.loads((folder / "checkpoint.json").read_text(
        encoding="utf-8"))
    config = spec.get("config")
    chunk_sizes = spec.get("chunk_sizes") or []
    if chunk_sizes:
        migrator = CheckpointedMigrator(config)
        records = spec["records"]
        offset = 0
        for size in chunk_sizes:
            migrator.add_chunk(records[offset:offset + size])
            offset += size
        state = json.loads(json.dumps(migrator.export_state()))
        resumed = CheckpointedMigrator.from_state(state)
        resumed.add_chunk(records[offset:])
        result = resumed.finalize()
    else:
        result = migrate_batch(spec["records"], config)
    expected = spec["expected"]
    problems = []
    for key, value in expected["summary"].items():
        if result["summary"].get(key) != value:
            problems.append(
                f"summary.{key}={result['summary'].get(key)} want {value}")
    if result["balances"] != expected["balances"]:
        problems.append(f"balances={result['balances']} "
                        f"want {expected['balances']}")
    reasons = [entry["reason"] for entry in result["rejected"]]
    if reasons != expected["rejected_reasons"]:
        problems.append(f"rejected={reasons} "
                        f"want {expected['rejected_reasons']}")
    verdict = reconcile(expected["balances"], result)
    if not verdict["ok"]:
        problems.append(f"reconcile failed: {verdict['mismatches']}")
    status = "PASS" if not problems else "FAIL"
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    print(f"{milestone['id']} {spec['probe']} {status} "
          f"settled={result['summary']['settled_count']} "
          f"elapsed_ms={elapsed_ms:.3f} "
          f"merkle={result['summary']['merkle_root'][:16]}")
    for problem in problems:
        print(f"  {problem}")
    return not problems


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(
        encoding="utf-8"))
    results = [check(milestone) for milestone in dag["milestones"]]
    ok = all(results)
    print("MILESTONE_REPLAY_PASS" if ok else "MILESTONE_REPLAY_FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
