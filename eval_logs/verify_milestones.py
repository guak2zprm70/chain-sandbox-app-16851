#!/usr/bin/env python3
"""Structural check of the milestone graph, trace, and checkpoints."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(
        encoding="utf-8"))
    milestones = dag["milestones"]
    ids = [item["id"] for item in milestones]
    problems = []
    if ids != ["M1", "M2", "M3", "M4"]:
        problems.append(f"unexpected milestone ids {ids}")
    seen = set()
    for item in milestones:
        for dep in item["depends_on"]:
            if dep not in seen:
                problems.append(f"{item['id']} depends on later {dep}")
        seen.add(item["id"])
        folder = ROOT / item["checkpoint"]
        for name in ("checkpoint.json", "README.md"):
            if not (folder / name).is_file():
                problems.append(f"missing {item['checkpoint']}/{name}")
    trace_lines = (ROOT / "milestones" / "trace.jsonl").read_text(
        encoding="utf-8").strip().splitlines()
    trace = [json.loads(line) for line in trace_lines]
    if [entry["milestone_id"] for entry in trace] != ids:
        problems.append("trace milestone order mismatch")
    for entry in trace:
        for field in ("timestamp", "wait_ms", "input_tokens",
                      "output_tokens", "milestone_id"):
            if field not in entry:
                problems.append(f"trace entry missing {field}")
    replay_log = ROOT / "eval_logs" / "milestone_replay.txt"
    replay_pass = (replay_log.is_file()
                   and "MILESTONE_REPLAY_PASS" in replay_log.read_text(
                       encoding="utf-8"))
    report = {
        "milestones": ids,
        "edges": dag["edges"],
        "acyclic": not problems,
        "trace_entries": len(trace),
        "checkpoints_present": all(
            (ROOT / item["checkpoint"] / "checkpoint.json").is_file()
            for item in milestones),
        "replay_pass_recorded": replay_pass,
        "problems": problems,
    }
    out = ROOT / "eval_logs" / "milestones_report.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"milestones ok={not problems} trace_entries={len(trace)} "
          f"replay_pass_recorded={replay_pass}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
