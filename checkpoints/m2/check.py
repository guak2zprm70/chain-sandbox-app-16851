"""Checkpoint probe for milestone M2: Finality gate, orphan exclusion, and duplicate handling.

Loads the probe records beside this file, runs them through the
current engine, and compares summary, balances and rejection reasons
with the expected document. Exit code 0 means the probe holds.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "environment"))

MILESTONE = "M2"
PROBE = "m2_finality_dedupe"


def run_probe():
    document = json.loads((HERE / "checkpoint.json").read_text(
        encoding="utf-8"))
    assert document["milestone"] == MILESTONE, document["milestone"]
    assert document["probe"] == PROBE, document["probe"]
    from app.settlement import CheckpointedMigrator, migrate_batch

    records = document["records"]
    config = document.get("config")
    chunk_sizes = document.get("chunk_sizes") or []
    if chunk_sizes:
        migrator = CheckpointedMigrator(config)
        offset = 0
        for size in chunk_sizes:
            migrator.add_chunk(records[offset:offset + size])
            offset += size
        if offset < len(records):
            state = json.loads(json.dumps(migrator.export_state()))
            migrator = CheckpointedMigrator.from_state(state)
            migrator.add_chunk(records[offset:])
        result = migrator.finalize()
    else:
        result = migrate_batch(records, config)
    expected = document["expected"]
    problems = []
    if result["summary"] != expected["summary"]:
        problems.append(f"summary {result['summary']}")
    if result["balances"] != expected["balances"]:
        problems.append(f"balances {result['balances']}")
    reasons = [entry["reason"] for entry in result["rejected"]]
    if reasons != expected["rejected_reasons"]:
        problems.append(f"rejected_reasons {reasons}")
    return problems


def main():
    problems = run_probe()
    if problems:
        print("M2 checkpoint FAILED")
        for problem in problems:
            print(problem)
        return 1
    print("M2 checkpoint OK (m2_finality_dedupe)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
