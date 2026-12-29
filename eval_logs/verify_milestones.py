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
    expected_dirs = ["checkpoints/m1", "checkpoints/m2",
                     "checkpoints/m3", "checkpoints/m4"]
    checkpoint_dirs = [item.get("checkpoint_dir")
                       for item in milestones]
    if checkpoint_dirs != expected_dirs:
        problems.append(
            f"unexpected checkpoint_dir values {checkpoint_dirs}")
    seen = set()
    for item in milestones:
        for dep in item["depends_on"]:
            if dep not in seen:
                problems.append(f"{item['id']} depends on later {dep}")
        seen.add(item["id"])
        folder = ROOT / item["checkpoint_dir"]
        for name in ("checkpoint.json", "README.md"):
            if not (folder / name).is_file():
                problems.append(
                    f"missing {item['checkpoint_dir']}/{name}")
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
        for field in ("wait_ms", "input_tokens", "output_tokens"):
            value = entry.get(field)
            if (not isinstance(value, int) or isinstance(value, bool)
                    or value < 0):
                problems.append(
                    f"trace {entry.get('milestone_id')} {field} "
                    f"is not a nonnegative integer: {value!r}")
    replay_log = ROOT / "eval_logs" / "milestone_replay.txt"
    replay_pass = (replay_log.is_file()
                   and "MILESTONE_REPLAY_PASS" in replay_log.read_text(
                       encoding="utf-8"))
    report = {
        "milestones": ids,
        "edges": dag["edges"],
        "acyclic": not problems,
        "checkpoint_dirs": checkpoint_dirs,
        "trace_entries": len(trace),
        "trace_tokens_nonnegative": all(
            isinstance(entry.get(field), int)
            and not isinstance(entry.get(field), bool)
            and entry[field] >= 0
            for entry in trace
            for field in ("input_tokens", "output_tokens")),
        "checkpoints_present": all(
            (ROOT / item["checkpoint_dir"] / "checkpoint.json").is_file()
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
